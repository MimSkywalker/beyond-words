# Beyond Words

A bilingual (Persian and English) linguistics website, built with Django and PostgreSQL.

The shared core, the page shell, the résumé, the contact page and the lessons of the linguistics
school are ready. The other sections (publications and journal) are placeholder pages for now.

## Features

- **Bilingual site:** Persian (right to left) under `/fa/` and English (left to right) under
  `/en/`, with Jalali dates and Persian digits on the Persian pages. An item without an English
  translation is not listed in English, and its English address leads to the Persian page.
- **Markdown engine:** tables, task lists, footnotes, formulas and diagrams, together with
  features of Obsidian: callouts, `[[wikilinks]]`, `![[image.jpg|300]]`, highlights, tags and
  comments. Phonetic text and sound rules get their own font and keep their order in Persian
  text. The HTML is cleaned before it is stored.
- **Live editor:** a Markdown editor for each language, with a preview made by the same engine
  as the site.
- **Image library:** photos are made smaller on upload, lose their private metadata, and are
  used in a text by their name.
- **Résumé:** education, certificates, work, skills, awards and talks, ordered by dragging, with
  a PDF file for each language. Years are typed in both calendars. An item is in the English
  résumé when its main texts are translated. The page also has a layout for printing on A4.
- **Contact:** the services, a contact form, and the messages in the admin with the number of
  unread ones. New messages also arrive by email.
- **Admin:** in Persian, with the colors of the site, and with switches that show or hide each
  section.
- **No outside requests:** fonts, icons and scripts are all served by the site itself.

## Requirements

- Linux or WSL2
- Python 3.12 or newer
- PostgreSQL 14 or newer

Node.js is not needed.

## Setup

Run every command from the project folder.

1. Create the virtual environment and install the packages:

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements-dev.txt
   .venv/bin/pre-commit install
   ```

2. Create a PostgreSQL user and database. The tests need the `CREATEDB` permission,
   because they create a temporary database:

   ```sql
   CREATE ROLE your_db_user LOGIN CREATEDB PASSWORD 'your_db_password';
   CREATE DATABASE your_db_name OWNER your_db_user;
   ```

3. Copy `.env.example` to `.env` and fill in your own values. Never commit `.env`.

4. Create the tables and an admin user:

   ```bash
   .venv/bin/python manage.py migrate
   .venv/bin/python manage.py createsuperuser
   ```

5. Start the site and open <http://localhost:8010>:

   ```bash
   .venv/bin/python manage.py runserver 8010
   ```

   For another port, also put it in `.env` as `DEV_PORT`: the demo audio needs it.

   To see the real error pages instead of Django's debug pages, put `DJANGO_DEBUG=off`
   before the command.

## Tests

```bash
.venv/bin/pytest -m "not e2e"          # fast tests
.venv/bin/pytest -m "not e2e" --cov    # fast tests with coverage
.venv/bin/pytest -m e2e                # browser tests
.venv/bin/pytest                       # all tests, one after another
.venv/bin/python scripts/run_tests.py  # all tests in five parallel parts, two to three times faster
```

On every push, GitHub runs the fast tests on Python 3.12 and PostgreSQL 14
(`.github/workflows/tests.yml`).

The parallel run needs about 2 GB of free memory. Each part has its own test database, which is
deleted at the end, also after a failure or Ctrl+C. The output of the parts is in
`test-results/parallel/`.

Some browser tests compare the pages with the reference images in `tests/e2e/snapshots/`.
The difference is saved in `test-results/snapshots/`. After a planned change of the look, save new
reference images and check them before you commit:

```bash
UPDATE_SNAPSHOTS=1 .venv/bin/pytest -m e2e tests/e2e/test_snapshots.py
```

The browser tests need Chromium. Install it once:

```bash
.venv/bin/playwright install chromium
```

If Chromium does not start because of missing system libraries, install them with
`sudo .venv/bin/playwright install-deps chromium`.

## Code style

Ruff checks the code before every commit. To run it by hand:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format .
```

## Styles

The site uses Tailwind CSS through its standalone program. Download it once
(this is the version for 64-bit Intel and AMD Linux):

```bash
mkdir -p bin
curl -fL -o bin/tailwindcss https://github.com/tailwindlabs/tailwindcss/releases/download/v4.3.5/tailwindcss-linux-x64
echo "e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc  bin/tailwindcss" | sha256sum -c
chmod +x bin/tailwindcss
```

Build the styles after every change in `templates/` or `assets/css/input.css`,
and commit the result together with the change:

```bash
./bin/tailwindcss -i assets/css/input.css -o static/css/site.css --minify
```

Add `--watch` to rebuild automatically while you work.

## Translations

Text in the code is English. The Persian translation is in `locale/fa` and needs `gettext`:

```bash
.venv/bin/python manage.py makemessages -l fa --ignore tests --add-location file
.venv/bin/python manage.py compilemessages -l fa --ignore .venv
```

Commit the `.po` and `.mo` files together.

## Rendered texts

Texts are written in Markdown and stored as ready HTML. The links and images in them are updated
after every change in the admin. To update everything by hand, for example after a scheduled item
is published:

```bash
.venv/bin/python manage.py render_content
```

## Styleguide

`/fa/dev/styleguide/` and `/en/dev/styleguide/` show a sample text with every feature of the
Markdown engine, and both editors with their live preview. Run `seed_demo` first for the images,
and log in to the admin for the editors. The page exists only in development, never in production.

## Contact form

Messages are saved in the database. One visitor can send 5 messages in an hour: the site counts
the saved ones with the same code, which is made from the address of the visitor and
`DJANGO_SECRET_KEY`. The address itself is never saved or logged.

By default the address is the one that connects to the server, and `X-Forwarded-For` is ignored,
because a visitor can write anything in it. If the site runs behind proxies of its own, set
`TRUSTED_PROXY_COUNT` in `.env` to their number. The wrong number puts all visitors under one limit,
or lets them avoid it, so check it on every new server.

After a message is saved, an email in Persian goes to the address for receiving messages in the
site settings, or to the public email if that is empty. If sending fails, the message stays saved
and the log gets its number and the type of the error, without anything about the visitor.

In development, emails are printed in the terminal. To see them in a mail program, run
[Mailpit](https://mailpit.axllent.org/) and use the values in `.env.example`.

**In production, `EMAIL_HOST` and `DEFAULT_FROM_EMAIL` are required.** If one is missing, the site
does not start, and the error names it. `.env.example` lists the other `EMAIL_` settings.

## Newsletter

A visitor signs up in two steps: the form, and then a button on the page of the link in the
confirmation email. An address that nobody confirmed is deleted 30 days after its last request.

Fateme writes a newsletter in the panel and presses "Send to all". That only puts it in the queue.
This command sends the emails, at most 20 in one run, so a cron job must run it every 5 minutes:

```bash
.venv/bin/python manage.py send_newsletters
```

- `SITE_URL` in `.env` is the address of the site for the links in emails. **Production needs it**,
  with `https://`. Development uses `http://localhost` with `DEV_PORT`.
- `NEWSLETTER_HOURLY_LIMIT` (100 by default) is the most newsletter emails in any 60 minutes. Keep
  it below the limit of the mail server, because confirmation emails are not counted.
- Two runs at the same time are safe: the second one does nothing.
- A refused address is tried three times, an hour apart, and is then "failed". The panel has a
  button to try the failed ones again.
- If a run breaks while an email is leaving, that email becomes "not certain" and is never sent
  again. So a person can miss an email, but never gets it twice.

## Sample lessons

`school/sample_lessons/` has two lessons as Markdown files in the style of Obsidian. Run this once
on the live site to add them as drafts:

```bash
.venv/bin/python manage.py create_sample_lessons
```

After that they are normal lessons, to edit, publish or delete in the admin. The command remembers
that it ran: running it again changes nothing and never brings a deleted lesson back. A lesson or
image that already has the same address or name is left alone.

## Demo data

```bash
.venv/bin/python manage.py seed_demo
```

Use `--only <app>` for one app, and `--reset` to delete the demo data and create it again.
It makes the site settings, sample texts for the profile of the default author, three sample
images, twenty invented newsletter subscribers and two newsletters. Images with the same names are kept.
Site settings that are already filled in are kept, but `--reset` replaces them with the demo values.

For the résumé it makes invented items and one sample PDF file for each language, printed by the
Chromium of the browser tests. If that browser is missing or fails, a note shows the error,
everything else is made, and sample PDF files that are already there are kept.
The files show the site name of the moment they were printed: `--reset` prints them again.
`--only resume --reset` deletes only items that are exactly as they were made and PDF files that
hold a hidden demo mark, so edited items and uploaded files are kept.

For the contact page it makes five sample messages. `--only contact --reset` deletes only messages
that are exactly the same as a sample, whether they are read or not. It never touches the services
or a real message. The page stays hidden until it is turned on in the site settings.

For the school it makes six topics and twelve lessons, with the two sample lessons as published
ones, questions, drawn covers and PDF files. `--only school --reset` deletes only lessons that are
exactly as they were made, together with their files.

The command refuses to run when `DEBUG` is off, unless `--allow-staging` is given.
Never use that option on the live site.

## Vendor files

`static/vendor/` holds libraries from npm. They are part of the repository, so the site needs
no other server. Each folder has its license.

| Library | Version | Used for | Changes |
| --- | --- | --- | --- |
| [EasyMDE](https://www.npmjs.com/package/easymde/v/2.21.0) | 2.21.0 | The Markdown editor of the admin | None. These are the two files of `dist/` |
| [KaTeX](https://www.npmjs.com/package/katex/v/0.19.1) | 0.19.1 | Formulas | Only the WOFF2 fonts are kept, and `katex.min.css` names no other format |
| [Lucide](https://www.npmjs.com/package/lucide-static/v/1.95.0) | 1.95.0 | Icons | None. Only the icons that the site uses are kept, from `icons/` |
| [Mermaid](https://www.npmjs.com/package/mermaid/v/12.4.1) | 12.4.1 | Diagrams | None. These are `mermaid.esm.min.mjs` and its folder in `chunks/`, without the source maps |

A page downloads KaTeX or Mermaid only if its text has a formula or a diagram.

To remove the other font formats from a new version of KaTeX:

```bash
sed -E -i 's/,url\([^)]*\.woff\) format\("woff"\),url\([^)]*\.ttf\) format\("truetype"\)//g' static/vendor/katex/katex.min.css
```

Files over 500 KB cannot be committed. Two files of Mermaid are exempt by name in
`.pre-commit-config.yaml`; update those names together with Mermaid.

## Font licenses

Both fonts are licensed under the SIL Open Font License 1.1.

- Shabnam: see `static/fonts/shabnam/LICENSE.txt`.
- EB Garamond: see `static/fonts/eb-garamond/OFL.txt`. The files are the variable fonts from
  [google/fonts](https://github.com/google/fonts/tree/f8c1d3d6cc75e30d77130bdcbfbff27e3b6233fe/ofl/ebgaramond),
  converted to WOFF2 with every glyph kept.
