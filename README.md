# VASH-EXP AI Assistants

A Python-based suite of AI assistants (**Nova**, **MJ**, and **Eleven**) from [novavoiceassistantopensource/VASH-EXP](https://github.com/novavoiceassistantopensource/VASH-EXP).

## How to Use

1. **Download the ZIP file**
   - Go to [https://github.com/novavoiceassistantopensource/VASH-EXP](https://github.com/novavoiceassistantopensource/VASH-EXP).
   - Click the green **Code** button and select **Download ZIP**.

2. **Extract on your laptop**
   - Right-click the downloaded ZIP file, select **Extract All...**, and extract it to a folder on your laptop (for example, `E:\VASH-EXP` or your Desktop).

3. **Download & install Python (if you don't have it)**
   - This project is written completely in Python.
   - If you don't have Python installed, download it from [python.org/downloads](https://www.python.org/downloads/) (or run `setup.bat` below, which checks for Python and installs it via `winget` when available).
   - If installing manually from `python.org`, **check "Add python.exe to PATH"** before clicking Install.

4. **Download the required modules**
   - **Option A (Recommended on Windows):** Double-click `setup.bat` inside the extracted folder to install Python (if missing) and download all required Python modules automatically.
   - **Option B (Manual via terminal):** Open Command Prompt or PowerShell inside the extracted folder and run:
     ```bash
     pip install google-genai groq pydantic sounddevice vosk webrtcvad-wheels PyQt5 pyautogui mss pyperclip uiautomation pywin32 Send2Trash psutil websockets opencv-python pillow numpy scipy beautifulsoup4 python-docx python-pptx pypdf PyPDF2
     ```

5. **Run `run.py`**
   - Open a terminal inside the extracted folder and run:
     ```bash
     python run.py
     ```

6. **Enter the Access Key**
   - When the app asks for an access key, type the name of the assistant you want to use:
     - To use **MJ**, type: `mj`
     - To use **Eleven**, type: `eleven`
     - To use **Nova**, type: `nova`
