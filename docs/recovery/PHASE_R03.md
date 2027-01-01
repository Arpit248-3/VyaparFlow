# R3 · Customer message language

The optional message language is stored on the turn. A replay with a different override returns 409. Automatic hints use script and selected words. Ambiguous scripts can leave the hint unset. Decimal digit conversion and NFC comparison are limited to matching. The original customer text, quotation and inscription remain available. The server resolves the pickup using the India clock and checks supported product and quantity evidence. Suggested clarification text is editable and remains under owner control.

Five independent, fictional messages were sent to Gemini `gemini-3.5-flash-lite` on 1 January 2027 IST. Each expected an order for chocolate cupcakes at 17:00 IST on 2 January. All five returned a matching product and quantity with source evidence. The server resolved the time. The probe exercised the interpreter and resolver directly. The separate API tests used simulated provider responses.

|Language|Original request|Expected and observed quantity|Wall time|
|---|---|---:|---:|
|Kannada|ನಾಳೆ ಸಂಜೆ ೫ ಗಂಟೆಗೆ ಎರಡು ಕಪ್ ಕೇಕ್ ಬೇಕು|2|6,500 ms|
|Tamil|நாளை மாலை ௫ மணிக்கு ௩ கப் கேக் வேண்டும்|3|12,031 ms|
|Telugu|రేపు సాయంత్రం ౫ గంటలకు రెండు కప్ కేక్ కావాలి|2|6,860 ms|
|Marathi|उद्या संध्याकाळी ५ वाजता दोन कपकेक पाहिजे|2|13,141 ms|
|Bengali|আগামীকাল বিকেল ৫ টায় ৩ কাপকেক চাই|3|15,422 ms|

The local observations are in `.cache/r3_probe.json`. These five examples measure a narrow set of phrases. Native-speaker review and wider regional vocabulary, number words and catalogue aliases remain pending. The [conversation tests](../../tests/backend/test_conversations.py) also cover a mixed-language change, a repeated request, missing quantities, a payment claim, cancellation and a mismatched model quantity.

The launcher upgraded the existing SQLite database from 0006 to 0007. All 14 application tables matched on their original columns. The new column was null on existing turns. Integrity and foreign-key checks passed. [Migration](../../migrations/versions/0007_message_language.py)
