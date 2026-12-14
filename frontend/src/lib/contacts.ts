// Контакты Markly — задаются переменными окружения, иначе показываем рабочие значения по умолчанию.
export const CONTACTS = {
  email: process.env.NEXT_PUBLIC_CONTACT_EMAIL || "hello@markly.study",
  telegram: process.env.NEXT_PUBLIC_CONTACT_TELEGRAM || "markly_support",
  instagram: process.env.NEXT_PUBLIC_CONTACT_INSTAGRAM || "markly.study",
  phone: process.env.NEXT_PUBLIC_CONTACT_PHONE || "+998 90 000 00 00",
};

export const contactLinks = {
  email: `mailto:${CONTACTS.email}`,
  telegram: `https://t.me/${CONTACTS.telegram}`,
  instagram: `https://instagram.com/${CONTACTS.instagram}`,
  phone: `tel:${CONTACTS.phone.replace(/[^+\d]/g, "")}`,
};
