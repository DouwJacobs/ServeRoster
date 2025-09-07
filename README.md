# Roster Scheduler 📅

This Python script automatically generates a fair weekly roster schedule based on people availability, leader weights, and pair preferences — and uploads it directly to Google Sheets.

---

## ✨ Features
- ✅ **Reads input** from Google Sheets (People, Unavailability, Pair Preferences, Settings)
- ✅ **Generates an optimized schedule** using Linear Programming (via `PuLP`)
- ✅ **Ensures fairness** by balancing assignments across people
- ✅ **Handles unavailability** and soft pair preferences
- ✅ **Updates Google Sheets** with the schedule and distribution counts

---

## 📦 Installation

1. **Clone or download** this repository.

2. **Create and activate a virtual environment (recommended):**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # macOS/Linux
   venv\Scripts\activate     # Windows
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

---

## 🔑 Google Sheets Setup

1. **Create a Google Service Account**
   - Go to [Google Cloud Console](https://console.cloud.google.com/)
   - Create a service account and download the JSON key file
   - Rename the file to `service_account.json` and place it in the project folder

2. **Share your Google Sheet**
   - Share the sheet with the service account email (found in the JSON key)
   - Give **Editor** access

3. **Google Sheet Tabs**
   Ensure your Google Sheet has these worksheets:
   - **Settings**
     | Start Date | End Date   | Slots per Week |
     |------------|-----------|---------------|
     | 2025-09-01 | 2025-12-31 | 3             |
   - **People**
     | Person | IsLeader |
     |--------|----------|
     | John   | TRUE     |
     | Sarah  | FALSE    |
   - **Unavailability**
     | Date       | Person |
     |------------|--------|
     | 2025-09-08 | John   |
   - **PairPreferences**
     | Person1 | Person2 |
     |---------|---------|
     | John    | Sarah   |
   - **InCharge**
     | Leader |
     |--------|
     | John   |
     | Sarah  |

---

## ▶️ Running the Script

```bash
python main.py
```

When complete, the script will:
- Generate the schedule
- Calculate the distribution of assignments
- Upload both to Google Sheets (creating `Schedule` and `Distribution` tabs if they don’t exist)

---

## 📂 Project Structure

```
.
├── main.py                 # The scheduler script
├── service_account.json    # Your Google Service Account key
├── requirements.txt        # Dependencies
└── README.md               # This file
```

---

## 🛠 Troubleshooting
- **No access to sheet?**  
  Double-check that the service account email has edit access.
- **Module not found?**  
  Run `pip install -r requirements.txt` again inside your virtual environment.
