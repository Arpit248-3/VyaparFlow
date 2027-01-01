# R4 · Interface languages

The header offers English, Hindi, Kannada, Tamil and Telugu. Interface preference persists locally. Message and speech hints are independent. The interface uses the existing English phrase keys, with regional dictionaries and localized currency and date formatting. The India business clock and saved paise remain canonical.

Chromium checked each regional language at 360 px, retained the active name and message, confirmed no horizontal page overflow and preserved the choice after reload. The existing Hindi test checks text and persistence at 320 px. An additional focus stop in the header required extending the keyboard regression to check the language control before theme selection and connection retry.

Translated wording is provisional. The current checks cover selected flows. Native-speaker review, comparison across every screen and theme, and full localization of dynamically generated customer replies and server errors remain pending. [Dictionaries](../../src/regional.ts) · [Browser tests](../../tests/browser/conversations.spec.ts)
