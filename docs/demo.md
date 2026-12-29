# Demo

About five minutes. Use one of the public PDFs in `backend/config/ground_truth/pdfs/`.

## Before

1. `OPENAI_API_KEY` is in `.env`, and the OpenAI account has credit.
2. `docker compose up -d --build`, then open http://localhost:5173. Database and Redis show **Up**.
3. Make one draft in advance, in case the network fails during the demo.

## Steps

1. **Upload a protocol.** Pick a PDF and paste its source URL from `manifest.json`. The status goes to **Text extracted**.
2. **Open it** and click **Draft with AI**. A draft can take a minute; meanwhile, show the text by page.
3. **Click a value**, such as the wavelength. The source panel jumps to the page and highlights the quote. This is the main point: every value can be checked.
4. **Show the rule check.** Errors and warnings are next to the fields. Fixed rules find them, not the AI.
5. **Show "Not stated".** The AI leaves a field empty instead of guessing.
6. **Show the evaluation report** in `backend/config/ground_truth/results/`.

## Say openly

- The evaluation is **provisional** until a person has checked the 20 labels. It shows how far one AI agrees with others, not accuracy.
- Drafts are read-only. Editing, approval, login and the audit log come next (PTCL-7).
- The rules check that a quote is on its page, not that it supports the value. That stays the reviewer's job.
