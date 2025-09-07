import pandas as pd
import pulp
import gspread
from oauth2client.service_account import ServiceAccountCredentials
from datetime import datetime, timedelta
from collections import defaultdict

# ----------------- GOOGLE SHEETS SETUP -----------------
SHEET_NAME = "RosterScheduler"
SERVICE_ACCOUNT_FILE = "service_account.json"
LEADER_WEIGHT = 0.8

scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
creds = ServiceAccountCredentials.from_json_keyfile_name(SERVICE_ACCOUNT_FILE, scope)
client = gspread.authorize(creds)
sheet = client.open(SHEET_NAME)

def read_inputs_from_sheet():
    settings = pd.DataFrame(sheet.worksheet("Settings").get_all_records())
    people_df = pd.DataFrame(sheet.worksheet("People").get_all_records())
    unavail_df = pd.DataFrame(sheet.worksheet("Unavailability").get_all_records())
    pairs_df = pd.DataFrame(sheet.worksheet("PairPreferences").get_all_records())
    incharge_df = pd.DataFrame(sheet.worksheet("InCharge").get_all_records())

    start_date = datetime.strptime(settings.loc[0, "Start Date"], "%Y-%m-%d")
    end_date = datetime.strptime(settings.loc[0, "End Date"], "%Y-%m-%d")
    slots = int(settings.loc[0, "Slots per Week"])

    # Generate Sundays
    sundays = []
    current = start_date
    while current.weekday() != 6:  # Sunday=6
        current += timedelta(days=1)
    while current <= end_date:
        sundays.append(current)
        current += timedelta(days=7)

    unavailable = defaultdict(list)
    for _, row in unavail_df.iterrows():
        date = datetime.strptime(row["Date"], "%Y-%m-%d")
        if date in sundays:
            unavailable[sundays.index(date)].append(row["Person"])

    pair_preferences = [(row["Person1"], row["Person2"]) for _, row in pairs_df.iterrows()]
    people = people_df["Person"].tolist()
    leaders = people_df.loc[people_df["IsLeader"] == True, "Person"].tolist()
    incharge = incharge_df["Leader"].tolist()

    return people, sundays, slots, unavailable, pair_preferences, leaders, incharge


# ----------------- LP SCHEDULER -----------------
def generate_full_schedule_linearized(
    people, weeks, slots,
    unavailable=None,
    pair_preferences=None,
    leaders=None,
    in_charge=None
):
    problem = pulp.LpProblem("LinearSchedule", pulp.LpMinimize)
    x = pulp.LpVariable.dicts("x", (people, range(weeks), range(slots)), cat="Binary")
    y = pulp.LpVariable.dicts("y", (in_charge, range(weeks)), cat="Binary") if in_charge else {}

    # ----------------- FAIRNESS -----------------
    max_assignments = pulp.LpVariable("max_assignments", lowBound=0, cat="Integer")
    min_assignments = pulp.LpVariable("min_assignments", lowBound=0, cat="Integer")

    for p in people:
        weight = LEADER_WEIGHT if leaders and p in leaders else 1.0
        total_p = pulp.lpSum([weight * x[p][w][s] for w in range(weeks) for s in range(slots)])
        problem += total_p <= max_assignments
        problem += total_p >= min_assignments

    # ----------------- CONSTRAINTS -----------------
    for w in range(weeks):
        for s in range(slots):
            # Two people per slot
            problem += pulp.lpSum([x[p][w][s] for p in people]) == 2

        # One slot per person per week
        for p in people:
            problem += pulp.lpSum([x[p][w][s] for s in range(slots)]) <= 1

    # Unavailability
    if unavailable:
        for w, unavailable_people in unavailable.items():
            for p in unavailable_people:
                if p in people:
                    for s in range(slots):
                        problem += x[p][w][s] == 0

    # ----------------- SOFT PAIR LINEARIZATION -----------------
    z = {}
    if pair_preferences:
        for (p1, p2) in pair_preferences:
            for w in range(weeks):
                for s in range(slots):
                    z[p1, p2, w, s] = pulp.LpVariable(f"z_{p1}_{p2}_w{w}_s{s}", cat="Binary")
                    # Linearization constraints
                    problem += z[p1, p2, w, s] <= x[p1][w][s]
                    problem += z[p1, p2, w, s] <= x[p2][w][s]
                    problem += z[p1, p2, w, s] >= x[p1][w][s] + x[p2][w][s] - 1

    # ----------------- IN-CHARGE CONSTRAINTS -----------------
    if in_charge:
        for w in range(weeks):
            problem += pulp.lpSum([y[p][w] for p in in_charge]) == 1

        max_incharge = pulp.LpVariable("max_incharge", lowBound=0, cat="Integer")
        min_incharge = pulp.LpVariable("min_incharge", lowBound=0, cat="Integer")
        for p in in_charge:
            problem += pulp.lpSum([y[p][w] for w in range(weeks)]) <= max_incharge
            problem += pulp.lpSum([y[p][w] for w in range(weeks)]) >= min_incharge
        problem += max_incharge - min_incharge

    # ----------------- OBJECTIVE -----------------
    pair_penalty = 0
    if pair_preferences:
        pair_penalty = pulp.lpSum([1 - z_var for z_var in z.values()])

    problem += (max_assignments - min_assignments) + pair_penalty

    # ----------------- SOLVE -----------------
    problem.solve(pulp.PULP_CBC_CMD(msg=False))

    # Extract schedule
    schedule = []
    counts = defaultdict(int)
    for w in range(weeks):
        week_schedule = []
        for s in range(slots):
            assigned_people = []
            for p in people:
                if pulp.value(x[p][w][s]) == 1:
                    assigned_people.append(p)
                    counts[p] += 1
            week_schedule.append(assigned_people)
        schedule.append(week_schedule)

    # Extract in-charge schedule
    incharge_schedule = []
    if in_charge:
        for w in range(weeks):
            for p in in_charge:
                if pulp.value(y[p][w]) == 1:
                    incharge_schedule.append(p)
                    break
    else:
        incharge_schedule = [None] * weeks

    return schedule, counts, incharge_schedule


# ----------------- HELPERS -----------------
def schedule_to_dataframe(schedule, sundays, slots, incharge_schedule):
    START_TIME = datetime.strptime("07:40", "%H:%M")
    SLOT_DURATION = timedelta(minutes=45)
    times = [(START_TIME + i * SLOT_DURATION).strftime("%H:%M") for i in range(slots)]
    formatted = [[" & ".join(slot) for slot in week] for week in schedule]

    df = pd.DataFrame(formatted, columns=times)
    df.insert(0, "In Charge", incharge_schedule)  # Add in-charge as first column
    df.index = [d.strftime("%Y-%m-%d") for d in sundays]
    return df

def calculate_distribution(counts):
    df = pd.DataFrame(counts.items(), columns=["Person", "Count"]).sort_values("Count", ascending=False)
    return df

def schedule_to_gsheet_table(schedule, sundays, slots, incharge_schedule):
    """
    Converts the schedule into a 2D list ready for Google Sheets.
    Each slot is joined as "Person1 & Person2", with an In Charge column.

    Returns: list of lists (first row is headers)
    """
    START_TIME = datetime.strptime("07:40", "%H:%M")
    SLOT_DURATION = timedelta(minutes=45)

    # Generate headers (time slots)
    times = [(START_TIME + i * SLOT_DURATION).strftime("%H:%M") for i in range(slots)]
    headers = ["Date", "In Charge"] + times

    # Build rows
    rows = []
    for week_idx, week in enumerate(schedule):
        date_str = sundays[week_idx].strftime("%Y-%m-%d")
        row = [date_str, incharge_schedule[week_idx]]
        for slot in week:
            row.append(" & ".join(slot))  # Combine people in the slot
        rows.append(row)

    return [headers] + rows  # First row is the table header

def write_to_sheet(df_schedule, df_distribution):
    # Update Schedule Sheet
    if "Schedule" in [ws.title for ws in sheet.worksheets()]:
        schedule_ws = sheet.worksheet("Schedule")
    else:
        schedule_ws = sheet.add_worksheet(title="Schedule", rows=str(len(df_schedule)+1), cols=str(len(df_schedule.columns)+1))
    schedule_ws.clear()
    schedule_ws.update([["Date"] + df_schedule.columns.tolist()] + [[idx] + row for idx, row in zip(df_schedule.index, df_schedule.values.tolist())])

    # Update Distribution Sheet
    if "Distribution" in [ws.title for ws in sheet.worksheets()]:
        dist_ws = sheet.worksheet("Distribution")
    else:
        dist_ws = sheet.add_worksheet(title="Distribution", rows=str(len(df_distribution)+1), cols="2")
    dist_ws.clear()
    dist_ws.update([df_distribution.columns.tolist()] + df_distribution.values.tolist())


# ----------------- MAIN -----------------
if __name__ == "__main__":
    people, sundays, slots, unavailable, pair_preferences, leaders, incharge = read_inputs_from_sheet()

    schedule, counts, incharge_schedule = generate_full_schedule_linearized(
        people, len(sundays), slots,
        unavailable=unavailable,
        pair_preferences=pair_preferences,
        leaders=leaders,
        in_charge=incharge
    )

    df_schedule = schedule_to_dataframe(schedule, sundays, slots, incharge_schedule)
    df_distribution = calculate_distribution(counts)

    write_to_sheet(df_schedule, df_distribution)

    print("✅ Schedule & Distribution generated and uploaded to Google Sheets!")
