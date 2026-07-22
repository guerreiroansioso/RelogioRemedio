# Medication Clock

A simple PySide6 desktop app to control medicine times.

## How it works

Enter the medicine name, dose, first time, interval, and how many days to repeat. For example, first time `08:00`, interval `8 hours`, and repeat `2 days` creates doses across the next 48 hours.

Each dose is shown as its own row in the schedule table:

```text
Date | Time | Name | Dose | Taken | Notes
```

The table is ordered by scheduled date and time, so doses after midnight appear on the next date. Use the `Taken` checkbox in a row to mark that specific medicine date and time as taken.

## Run

```powershell
python -m pip install -r requirements.txt
python main.py
```
