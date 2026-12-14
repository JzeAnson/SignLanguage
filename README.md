# ASL Sign Language Translator

Use your webcam to turn American Sign Language (ASL) signs into editable text. You can spell a message one letter at a time or sign one of eight supported words. The app can also read your message aloud.

| Recognition mode | What the app recognizes |
| --- | --- |
| **Alphabet (A-Z)** | Individual letters from A to Z |
| **Words (8 Signs)** | FATHER, HELLO, HELP, I, MORE, NO, PLEASE, YES |

The app recognizes individual signs. It can make mistakes and doesn't interpret full ASL sentences. Both trained models are included in the [models](models/) folder, so you can start without training anything.

## First-time setup

You'll need a Windows PC or Mac, a webcam, and an internet connection to install the software. Speakers or headphones are optional.

1. Install [Python](https://www.python.org/downloads/). We recommend **Python 3.11** with Tkinter, the library that displays the app window. On Windows, keep the Python launcher enabled during installation.
2. Open the [project on GitHub](https://github.com/JzeAnson/SignLanguage), select **Code → Download ZIP**, and extract the ZIP file. If you already have the project folder, skip this step.
3. Open the folder containing `requirements.txt`, `src`, and `models`. Run all commands from this folder.

Choose your operating system below. Run each line separately and wait for it to finish. The first command creates a private Python environment called `.venv` for this project. The packages can take several minutes to download.

### Windows

In File Explorer, open the project folder, type `powershell` in the address bar, and press **Enter**.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.main
```

### macOS

Open **Terminal**, type `cd ` with a space after it, drag the project folder into Terminal, and press **Return**.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m src.main
```

The app opens with the camera off. Keep the terminal window open while using the app.

## Try your first message

1. Choose **Words (8 Signs)** and click **Start Camera**. Allow camera access if prompted.
2. Face the camera in good lighting. Keep your hand in view and make the ASL sign for **YES**.
3. Watch the detected word and the blue progress bar. When the same sign stays recognized for **0.4 seconds**, the app adds it to **Transcript**.
4. Lower your hand until the detected word disappears, then sign **YES** again. You should see `YES YES`. Holding the same sign continuously adds it only once.
5. Click inside **Transcript** to correct any mistakes. Click **Speak** to hear the whole message, or **Stop** to interrupt playback.
6. Click **Stop Camera** when you're done. Copy any text you want to keep before clearing it or closing the app.

**Want to try speech without a webcam?** Type `Hello, I need help.` into **Transcript** and click **Speak**.

### Other controls

| Control | What it does |
| --- | --- |
| **Auto-speak** | Reads each new sign aloud when it's added to the transcript. |
| **Space** | Adds a space between fingerspelled words. Words mode adds spaces automatically. |
| **Clear** | Erases the transcript and stops speech. |
| **Mirror** | Flips the camera image horizontally, like a mirror. |
| **Minimum confidence** | Raise it to filter out uncertain guesses. Lower it slightly if the app misses signs. |

## Run the app again

Open a terminal in the same project folder. You only need the launch command for your system.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m src.main
```

**macOS Terminal**

```bash
.venv/bin/python -m src.main
```

## Troubleshooting

| Problem | What to try |
| --- | --- |
| The terminal can't find `py` or `python3.11` | Check that Python 3.11 is installed, then reopen the terminal. On Windows, check that the Python launcher is installed too. |
| Python can't find `src`, `requirements.txt`, or a model file | Open the extracted project folder, not the `src` folder. Check that `models` contains both `.pt` files and both `.json` files. |
| A Python package is missing | Repeat the install command for your system, then launch with the `.venv` command above. If the missing module is `_tkinter`, install Python with Tcl/Tk support and recreate the virtual environment. |
| The camera won't open | Close other apps using the webcam. Check camera permissions for desktop apps on Windows or your terminal app on macOS, then restart the app. |
| The transcript stays empty | Check the selected mode, move your hand into good light, and hold the sign until the progress bar fills. |
| There's no sound | Check your audio output and volume. Type a short message and click **Speak**. For automatic playback, turn on **Auto-speak**. Windows uses PowerShell and System.Speech. macOS uses its built-in speech synthesizer. |
