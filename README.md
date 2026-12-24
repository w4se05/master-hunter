<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="static/brand/logo-on-dark.svg">
    <img src="static/brand/logo.svg" alt="Fullride" height="56">
  </picture>
</h1>

**Which funded master's can you actually enter?**

Fullride is a free app that runs on your own computer. It reads your CV, searches the live web for fully funded master's
programmes, and shows which ones fit you and which ones you can really apply for. Every rule it shows comes with the exact
words from the page it read, so you can check it yourself.

> **Always read the official page before you apply.** An AI does the reading, and it can be wrong or miss things.
> Fullride never applies for you and never sends anything to a university.

![The start page. On the right it asks for your CV](docs/start.jpg)

**On this page:** [What you need](#what-you-need) · [Install](#install-step-by-step) · [Use it](#how-to-use-it) ·
[Read the results](#what-the-results-mean) · [Use another AI](#use-another-ai) · [Privacy](#your-privacy) ·
[Problems](#if-something-goes-wrong)

## What you need

- A computer with an internet connection. Fullride was tested on Windows 11. It should also work on macOS and Linux, but
  nobody has tested that yet.
- **An AI.** Fullride is free, but it needs an AI to read the pages. Choose one:

| | Good for | What you need |
| --- | --- | --- |
| **Claude Code** (recommended) | Most people. It is the only one that was tested with real searches | A Claude account that can use Claude Code |
| **Another AI** | People who already use another AI service, or run one on their own computer | See [Use another AI](#use-another-ai) |

You do not need to know how to program. Plan about 20 minutes for the first setup.

## Install, step by step

### 1. Install Python

Python is the language Fullride is written in.

1. Go to [python.org/downloads](https://www.python.org/downloads/) and download the newest version (3.11 or higher).
2. Open the downloaded file. **On Windows, tick "Add python.exe to PATH"** if you see that box, then install.

### 2. Install Claude Code

Skip this step if you use another AI.

1. Follow the instructions on [claude.com/claude-code](https://claude.com/claude-code).
2. Open a terminal. On Windows, press the Start button, type `powershell` and press Enter. On a Mac, open the app called
   Terminal.
3. Type `claude`, press Enter, and log in when it asks. You only do this once. Then close the window.

### 3. Download Fullride

1. At the top of this GitHub page, press the green **Code** button, then **Download ZIP**.
2. Unpack the ZIP. On Windows, right-click it and choose **Extract All**. Do not start Fullride from inside the ZIP.
3. Move the folder somewhere with a short path, such as `C:\Fullride`. Very long paths can cause an error on Windows.

### 4. Start it

- **Windows:** open the folder and double-click **start.bat**. If Windows shows a blue warning, it is because the file came
  from the internet. You can open `start.bat` in Notepad first to see what it does.
- **Mac or Linux:** open a terminal in the folder and type `python3 run.py`.

The first start takes a minute or two, because it installs what it needs inside its own folder. Then your browser opens
Fullride. **Keep the black window open** while you use the app.

To stop, close that window. To start again another day, repeat only step 4.

## How to use it

1. **Choose your CV.** A PDF or text file works. A scan or photo does not. Word users: save as PDF first.
2. **Check the text.** Fullride shows exactly what the AI will get. Delete anything you do not want to send.
3. **Press Analyse my CV.** After about half a minute you see your strongest points and the facts it found. If something is
   wrong or missing, correct it there.
4. **Choose how far to look.** *Quick* takes about 10 minutes and is a first look. *Deep* looks much further and can take
   more than an hour. Start with Quick.
5. **Press Start the search.** You can watch what it does. **Stop and keep results** keeps everything it found so far.
6. **Read the results.** One line per programme. **Why** opens the reasons below it, and **Compare** sets up to four
   programmes side by side. Open the name for the full record: every rule with its quote, the dates and the documents.
7. **Track this** keeps a programme on your own list, with your status, next action and notes. You can export the dates to
   your calendar.

**Night** at the top right switches to a dark page. Your browser remembers it.

When your CV changes, choose the newer one on the start page and search again.

![Results, best match first. The person and the scholarships are made up](docs/results.jpg)

## What the results mean

Each result answers two different questions.

**Does it suit you?** This is the AI's opinion, comparing your CV with what the programme teaches: Strong fit, Good fit,
Weak fit or Fit unclear. *You pick the programme* means one scholarship covers many programmes. Fullride then
suggests some that suit you. Ask the university whether the scholarship can be used there.

**Can you apply?** This is worked out from the rules on the pages:

| Word | Meaning |
| --- | --- |
| **Match** | You pass every rule, and official pages say so for your own start year |
| **Check** | Nothing rules you out, but something is still unknown. Read that part yourself |
| **Later** | You qualify, but only in a later round than your first possible one |
| **No** | A rule fails. The reason and the exact words are shown |

*Check* is the most common answer. Many schemes publish their rules only a few months before the deadline.

**Projected** means the date is copied from an earlier round. It is a guess, not a confirmed deadline.

Fullride cannot find everything. Some sites block automated visits. Those are listed under "Page could not be read", so you
can open them yourself.

## Use another AI

Fullride works with services that accept the "OpenAI chat format". Many do, including AIs that run on your own computer.

> **These have not been tested with real searches.** The connection was tested with a stand-in server only. Small or older
> models may misread rules. If you try one, compare a few results with the official pages, and tell us how it went in an
> [issue](https://github.com/w4se05/master-hunter/issues).

These AIs do not search the web by themselves here, so you need **two things: an AI and a web search service.**

**1. Make the settings file.** In the Fullride folder, copy `settings.example.txt` and name the copy `settings.txt`.
Open it in Notepad.

**2. Fill in the AI.**

| Service | `FULLRIDE_AI_URL` | Key |
| --- | --- | --- |
| OpenAI | `https://api.openai.com/v1` | [Get a key](https://platform.openai.com/api-keys) |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | [Get a key](https://aistudio.google.com/apikey) |
| OpenRouter (many models) | `https://openrouter.ai/api/v1` | [Get a key](https://openrouter.ai/keys) |
| Mistral | `https://api.mistral.ai/v1` | [Get a key](https://console.mistral.ai/) |
| Ollama, on your computer | `http://localhost:11434/v1` | Leave empty |
| LM Studio, on your computer | `http://localhost:1234/v1` | Leave empty |

`FULLRIDE_AI_MODEL` is the exact name of the model, copied from that service's own list.

**3. Fill in the web search.** Use one of these:

- **Tavily** (easiest): make an account at [tavily.com](https://www.tavily.com) and put the key in `FULLRIDE_SEARCH_KEY`.
  In December 2026 its free plan gave 1,000 searches a month.
- **SearXNG** (free, for technical users): run your own server, turn on its `json` format, and put its address in
  `FULLRIDE_SEARCH_URL`.

**4. Save the file and start Fullride again.**

Good to know:

- **It may cost money.** A key is usually paid per use, and a ChatGPT or Gemini subscription normally does not include it.
  A Quick search stops at 3 million tokens and a Deep search at 25 million. Look up your model's price first, and set a
  spending limit at the service if it has one.
- **Never share `settings.txt`.** It holds your keys. Git ignores it, so it is not uploaded by accident.
- **AI on your own computer:** the pages are long, so the model needs a large context, about 64,000 tokens. For Ollama,
  set `OLLAMA_CONTEXT_LENGTH=64000`. This needs a strong computer.

## Your privacy

Fullride has no accounts and no tracking. Your profile, results and saved pages stay in the `data` folder on your computer.
But the AI usually runs on a company's servers, so some text goes there:

| When | What the AI service gets |
| --- | --- |
| You press **Analyse my CV** | The CV text you see on the screen, once. Fullride first removes what is listed below. **It can miss something**, so check the text and delete the rest yourself |
| During a search | Your nationality, fields, degree, country preferences, graduation year, work hours and the summary of your background |
| Never | Your birth date and the university field of your profile |

This is what Fullride removes from the CV text, on your computer. In a file this happens before you see the text, and again
before it is sent. Text that you paste is cleaned when you press **Analyse my CV**:

| Removed | How it is found | What stays in |
| --- | --- | --- |
| Your full name, everywhere in the text, also in capitals or without accents | It is the first line, or it is in the first 10 lines, on or below a heading or label such as "Curriculum vitae", "Sơ yếu lý lịch" or "Họ và tên" | A name in another place, only a part of your name, or its words in another order. Further down, a name after "Full name", "Name:" or "Họ và tên" is removed only there |
| Addresses | A Vietnamese or English label such as "Địa chỉ", "Hộ khẩu thường trú" or "Address". The rest of the line goes, and the next line if the address continues after a comma | An address without a label, and more lines without a comma before them |
| Referees | A label such as "Người tham chiếu", "Người giới thiệu", "References" or "Referee". Everything goes until the next section heading or line with job dates | Referees without a label |
| Email, phone, links and birth date | Their usual form, or a label such as "Ngày sinh" or "Date of birth" | Unusual spellings |

Job dates and school names are kept, except inside the details of a referee.

The CV file itself is not kept. A web search service only gets the search words. To delete everything, delete the `data`
folder.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| "Python was not found" or the window closes at once | Install Python again and tick "Add python.exe to PATH" |
| "The folder path is too long" | Move the folder to `C:\Fullride`, delete the `.venv` folder in it and start again |
| "Claude Code is not installed" | Do step 2 of the installation, then start Fullride again |
| "Claude Code is logged out" | Open a terminal, type `claude`, log in, then press **Resume** |
| "Your Claude plan has reached its usage limit" | Wait until it resets, then press **Resume**. Nothing is lost |
| The browser page does not load | Check that the black window is still open, then go to `http://127.0.0.1:8765` |
| My CV has "almost no readable text" | It is probably a scan. Copy the text and use **Paste the text instead** |
| Something else | Open an [issue](https://github.com/w4se05/master-hunter/issues). Do not put your CV or keys in it, because everyone can read it |

## For developers

- Python, FastAPI, SQLite, plain HTML, CSS and JavaScript. No build step.
- Tests, offline: `python -m pytest` with the packages in `requirements.txt`.
- Live evaluation, uses your AI plan: `python -m evals.run`.
- Judge one official page from the command line: `python -m fullride.pipeline <address>`.
- All limits are in `fullride/config.py`. All AI calls are in `fullride/ask.py`.
- The screens are in `static/screens`, one file each. What they share is in `static/ui.js` and `static/forms.js`.
- Why things are the way they are: [DECISIONS.md](DECISIONS.md). Logo, colours and type: [docs/brand.md](docs/brand.md).
- **No scholarship names in the code.** Every search starts from the live web. A test checks this.

## License

[MIT](LICENSE). You can use, change and share it, also in your own projects, if you keep the license text.
