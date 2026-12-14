# ASL Sign Language Translator

Turn ASL letters (A–Z) and 8 supported signs into editable text and speech using your webcam.

## Quick start

Install [Git](https://git-scm.com/downloads) and [Python 3.11](https://www.python.org/downloads/). Open PowerShell or Terminal and run:

```sh
git clone https://github.com/JzeAnson/SignLanguage.git
cd SignLanguage
```

### Windows (PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.main
```

### macOS (Terminal)

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m src.main
```

Next time, run only the last command for your system from the `SignLanguage` folder.

## Try it

1. Choose **Alphabet** or **Words** and click **Start Camera**.
2. Hold a sign for **0.4 seconds** to add it to **Transcript**. Lower your hand to repeat it.
3. Click **Speak** to hear the transcript or enable **Auto-speak** to hear each new sign.
