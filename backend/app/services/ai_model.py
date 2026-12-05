"""
Инференс обученного ИИ-детектора через ONNX Runtime (без PyTorch в проде).

Активируется, если в .env задан AI_MODEL_DIR и в нём лежат:
  model.onnx                 — экспортированная модель-классификатор (2 класса)
  токенайзер (tokenizer.json / sentencepiece) — формат HuggingFace
  calibration.json           — temperature (+ опционально пороги)

Если каталог не задан или библиотеки/файлы отсутствуют — возвращает None,
и вызывающий код откатывается на эвристику (ai_detector.heuristic).
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

_session = None
_tokenizer = None
_temperature = 1.0
_calib: dict[str, Any] = {}
_loaded = False
_available = False

# Прод-пороги по умолчанию (совпадают с подсветкой предложений в ai_detector.ai_spans)
DEFAULT_DOC_THRESHOLD = 0.50
DEFAULT_SENT_THRESHOLD = 0.45

# Языки с измеренным FPR≤1% на holdout (остальные — «экспериментальная оценка»)
MEASURED_LANGS_DEFAULT = ("ru", "uz-Latn")
EXPERIMENTAL_LANGS_DEFAULT = ("uz-Cyrl", "en")


@dataclass
class OnnxModelInfo:
    available: bool
    model_dir: str
    version: str
    backbone: str
    temperature: float
    doc_threshold: float
    sent_threshold: float
    calib: dict[str, Any]
    thresholds_by_lang: dict[str, dict[str, Any]]


def _version_from_calib(calib: dict[str, Any], model_dir: str = "") -> str:
    """Имя версии из calibration / MODEL_VERSION — без зашитого -v3."""
    explicit = calib.get("model_version") or calib.get("version")
    if explicit:
        return str(explicit).strip()
    if model_dir:
        for name in ("MODEL_VERSION", "model_version.txt"):
            path = os.path.join(model_dir, name)
            if os.path.isfile(path):
                try:
                    text = open(path, encoding="utf-8").read().strip()
                except OSError:
                    text = ""
                if text:
                    return text
        base = os.path.basename(os.path.abspath(model_dir).rstrip(os.sep))
        if base.startswith("ai-") or re.search(r"-v\d", base):
            return base
    backbone = str(calib.get("backbone") or "onnx").lower()
    if "distilbert" in backbone:
        return "distilbert-onnx"
    if "xlm" in backbone or "roberta" in backbone:
        return "xlmr-onnx"
    return "onnx-detector"


def _load() -> bool:
    global _session, _tokenizer, _temperature, _calib, _loaded, _available
    if _loaded:
        return _available
    _loaded = True

    from app.config import settings
    model_dir = settings.AI_MODEL_DIR
    if not model_dir or not os.path.isdir(model_dir):
        return False
    onnx_path = os.path.join(model_dir, "model.onnx")
    if not os.path.isfile(onnx_path):
        logger.warning("AI_MODEL_DIR задан, но model.onnx не найден")
        return False
    try:
        import onnxruntime as ort
        from transformers import AutoTokenizer

        _tokenizer = AutoTokenizer.from_pretrained(model_dir)
        opts = ort.SessionOptions()
        # Прод — 2 ядра: внутриоперационный параллелизм важнее межоперационного.
        opts.intra_op_num_threads = max(1, int(settings.AI_ONNX_INTRA_THREADS or 2))
        opts.inter_op_num_threads = max(1, int(settings.AI_ONNX_INTER_THREADS or 1))
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        _session = ort.InferenceSession(
            onnx_path, sess_options=opts, providers=["CPUExecutionProvider"]
        )
        calib_path = os.path.join(model_dir, "calibration.json")
        _temperature = 1.0
        _calib = {}
        if os.path.isfile(calib_path):
            try:
                _calib = json.loads(open(calib_path, encoding="utf-8").read())
                _temperature = float(_calib.get("temperature", 1.0)) or 1.0
            except Exception:  # noqa: BLE001
                _temperature = 1.0
                _calib = {}
        _available = True
        logger.info(
            "Loaded ONNX AI-detector from %s (T=%.3f, ver=%s)",
            model_dir,
            _temperature,
            _version_from_calib(_calib, model_dir),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Cannot load ONNX AI-detector: %s", exc)
        _available = False
    return _available


def get_model_info() -> OnnxModelInfo:
    from app.config import settings

    ok = _load()
    calib = dict(_calib) if ok else {}
    by_lang = calib.get("thresholds_by_lang") or {}
    if not isinstance(by_lang, dict):
        by_lang = {}
    model_dir = settings.AI_MODEL_DIR or ""
    return OnnxModelInfo(
        available=ok,
        model_dir=model_dir,
        version=_version_from_calib(calib, model_dir) if ok else "unavailable",
        backbone=str(calib.get("backbone") or ""),
        temperature=float(_temperature) if ok else 1.0,
        doc_threshold=float(calib.get("doc_threshold", DEFAULT_DOC_THRESHOLD)),
        sent_threshold=float(calib.get("sent_threshold", DEFAULT_SENT_THRESHOLD)),
        calib=calib,
        thresholds_by_lang={str(k): dict(v) for k, v in by_lang.items() if isinstance(v, dict)},
    )


def detector_version_for_display(stored: str | None = None) -> str:
    """Подпись в UI/PDF: версия загруженной модели, иначе сохранённая на проверке."""
    if stored and str(stored).startswith("heuristic"):
        return str(stored)
    info = get_model_info()
    if info.available and info.version and info.version != "unavailable":
        return info.version
    return (stored or "").strip() or "unknown"


def _norm_lang_key(language: str | None) -> str:
    if not language:
        return "other"
    l = language.strip()
    if l in ("uz", "uzb", "uzbek"):
        return "uz-Latn"
    if l.lower().startswith("uz") and "cyr" in l.lower():
        return "uz-Cyrl"
    if l.lower().startswith("uz"):
        return "uz-Latn"
    return l


def lang_threshold_entry(language: str | None) -> dict[str, Any]:
    """Запись thresholds_by_lang для языка (может быть пустой)."""
    info = get_model_info()
    key = _norm_lang_key(language)
    return dict(info.thresholds_by_lang.get(key) or {})


def is_experimental_lang(language: str | None) -> bool:
    """True если для языка нет измеренного FPR≤1% (или явно experimental)."""
    key = _norm_lang_key(language)
    entry = lang_threshold_entry(language)
    status = str(entry.get("status") or "").lower()
    if status == "measured":
        return False
    if status in ("experimental", "unmeasured"):
        return True
    if key in EXPERIMENTAL_LANGS_DEFAULT or key == "en":
        return True
    if key in MEASURED_LANGS_DEFAULT:
        return False
    # mixed / other / неизвестный — не выдаём как измеренный прод-результат
    return True


def doc_threshold_for_lang(language: str | None) -> float:
    info = get_model_info()
    entry = lang_threshold_entry(language)
    if entry.get("doc") is not None:
        try:
            return float(entry["doc"])
        except (TypeError, ValueError):
            pass
    return float(info.doc_threshold)


def sent_threshold_for_lang(language: str | None) -> float:
    info = get_model_info()
    entry = lang_threshold_entry(language)
    if entry.get("sent") is not None:
        try:
            return float(entry["sent"])
        except (TypeError, ValueError):
            pass
    # Чуть ниже документного, если задан только doc
    if entry.get("doc") is not None:
        try:
            return max(0.05, float(entry["doc"]) - 0.05)
        except (TypeError, ValueError):
            pass
    return float(info.sent_threshold)


def require_onnx() -> OnnxModelInfo:
    """Для eval/отчётов вузу: эвристика запрещена."""
    info = get_model_info()
    if not info.available:
        raise RuntimeError(
            "Прод-детектор ONNX не загружен (AI_MODEL_DIR / model.onnx). "
            "Эвристика heuristic-v1 для отчёта точности вузу неприемлема — "
            "укажите AI_MODEL_DIR и перезапустите."
        )
    return info


def _softmax(x):
    import numpy as np
    e = np.exp(x - np.max(x))
    return e / e.sum()


def _batch_size() -> int:
    from app.config import settings

    try:
        return max(16, min(32, int(settings.AI_BATCH_SIZE or 24)))
    except (TypeError, ValueError):
        return 24


def predict_ai_probs_batch(
    texts: list[str], max_len: int = 256, batch_size: int | None = None
) -> list[float | None]:
    """Вероятности ИИ для списка текстов батчами по 16–32 (один run на батч)."""
    if not texts:
        return []
    if not _load():
        return [None] * len(texts)
    import numpy as np

    bs = batch_size or _batch_size()
    input_names = {i.name for i in _session.get_inputs()}
    # Группировка по длине: паддинг внутри батча — до самого длинного текста
    # батча, поэтому похожие длины должны идти вместе (иначе батч медленнее).
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    out: list[float | None] = [None] * len(texts)
    for i in range(0, len(order), bs):
        idx = order[i : i + bs]
        chunk = [texts[j] for j in idx]
        try:
            enc = _tokenizer(
                chunk, truncation=True, max_length=max_len,
                padding=True, return_tensors="np",
            )
            feeds = {k: v for k, v in enc.items() if k in input_names}
            logits = np.asarray(_session.run(None, feeds)[0], dtype=np.float64)
            logits = logits / max(_temperature, 1e-3)
            logits = logits - logits.max(axis=1, keepdims=True)
            exp = np.exp(logits)
            probs = exp / exp.sum(axis=1, keepdims=True)
            for j, p in zip(idx, probs):
                out[j] = float(p[1])
        except Exception as exc:  # noqa: BLE001
            logger.warning("ONNX AI-detector batch inference failed: %s", exc)
            # Фолбэк по одному — не роняем весь батч из-за одного текста
            for j in idx:
                out[j] = _predict_one(texts[j], max_len)
    return out


def _predict_one(text: str, max_len: int) -> float | None:
    try:
        import numpy as np

        enc = _tokenizer(
            text, truncation=True, max_length=max_len,
            padding=True, return_tensors="np",
        )
        feeds = {k: v for k, v in enc.items() if k in {i.name for i in _session.get_inputs()}}
        logits = _session.run(None, feeds)[0][0]
        logits = np.asarray(logits, dtype=np.float64) / max(_temperature, 1e-3)
        return float(_softmax(logits)[1])
    except Exception as exc:  # noqa: BLE001
        logger.warning("ONNX AI-detector inference failed: %s", exc)
        return None


def predict_ai_prob(text: str, max_len: int = 256) -> float | None:
    """Вероятность ИИ 0..1 по ONNX, или None если модель недоступна."""
    if not text or not text.strip():
        return None
    if not _load():
        return None
    return _predict_one(text, max_len)


def warmup() -> dict[str, Any]:
    """Прогрев при старте воркера: загрузка сессии + dummy-батч. Не роняет вызывающего."""
    import time

    t0 = time.perf_counter()
    ok = _load()
    if ok:
        dummy = ["Прогрев модели детектора искусственного интеллекта."] * 4
        predict_ai_probs_batch(dummy, max_len=256)
    info = get_model_info()
    return {
        "available": bool(ok),
        "version": info.version,
        "load_plus_warmup_s": round(time.perf_counter() - t0, 2),
    }


def predict_ai_percent(text: str, max_len: int = 512) -> float | None:
    """Доля ИИ (0..100) по ONNX.

    Короткий текст — один проход. Длинный — окна по ~280 слов со сдвигом,
    среднее вероятностей (иначе оценивался только титул/начало и % занижался
    относительно подсветки предложений).
    """
    if not text or not text.strip():
        return None
    words = text.split()
    if len(words) <= 320:
        p = predict_ai_prob(text, max_len=max_len)
        return None if p is None else round(p * 100, 1)

    window, step = 280, 160
    chunks: list[str] = []
    for i in range(0, len(words), step):
        chunk = " ".join(words[i : i + window])
        if len(chunk.split()) < 40:
            continue
        chunks.append(chunk)
        if i + window >= len(words):
            break
    if not chunks:
        return None
    probs = [p for p in predict_ai_probs_batch(chunks, max_len=max_len) if p is not None]
    if not probs:
        return None
    return round(sum(probs) / len(probs) * 100, 1)
