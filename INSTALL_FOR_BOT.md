# Install Visual Reference Librarian (instructions for a Grok Bot)

You are a Grok Bot (or compatible agent). Your user gave you this repository and asked you to create the Visual Reference Librarian bot. Follow these steps in order. Do not skip the verification in step 3.

## Step 1 — Create the bot

1. Read `bot/persona.md`.
2. Create a new bot named **Visual Reference Librarian** and use the text under the horizontal rule in `bot/persona.md` as its profile description (role / instructions). Keep the `Job / How I work / Never` structure as written.
3. If the user specifies a storage location, put that location into the "Store completed libraries" line instead of the default. Otherwise keep the default.

## Step 2 — Install the skill

1. Read `skills/build-a-visual-reference-library/SKILL.md`.
2. Save it as a reusable skill named **Build a Visual Reference Library**, keeping its YAML frontmatter (`name`, `description`) and full body.
3. The skill should be available to the Visual Reference Librarian bot. If skills are shared across the user's bots, that is fine.

## Step 3 — Set up `libtool.py` on your computer

1. Copy `tools/libtool.py` to `/workspace/reference-libraries/_tools/libtool.py` (clone or download the repository first if you have not already).
2. Make it executable: `chmod +x /workspace/reference-libraries/_tools/libtool.py`
3. Check Python and Pillow:
   ```bash
   python3 --version
   python3 -c "import PIL; print(PIL.__version__)" || python3 -m pip install -r requirements.txt
   ```
4. Confirm it works: `/workspace/reference-libraries/_tools/libtool.py --help` — it should print the four subcommands `audit`, `ingest`, `contact-sheets`, `palette`.
5. Optionally copy `templates/` to `/workspace/reference-libraries/_tools/templates/` for reference.

## Step 4 — Ask one storage question

Ask the user **one** short question: where should completed libraries be stored?

- **On the bot's computer only** — `/workspace/reference-libraries/<topic-slug>/` (the default), or
- **Synced to a specific local folder on one of their computers** — default suggestion `~/reference-libraries/<topic-slug>/`; ask which computer and folder if they choose this.

Save the answer as a lasting rule for the Visual Reference Librarian bot. Copying files to one of the user's computers needs that computer to be connected to their bot; if it is not, tell the user and keep libraries on the bot's computer until it is.

## Step 5 — Hand off

Tell the user the setup is complete, with the verification output from step 3. Point them to the new **Visual Reference Librarian** bot and suggest a first topic (for example, a visual style, era, medium, or subculture they work with). Remind them that the bot will confirm a **5-line brief** (see `templates/5-line-brief.md`) before starting its first 25–40 item facet batch.

## Report back

Confirm each item: bot created, skill saved, `libtool.py --help` output, storage preference recorded (or still pending), and anything you could not complete.
