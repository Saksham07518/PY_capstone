import csv
import os
from datetime import datetime
from collections import defaultdict, OrderedDict
import matplotlib.pyplot as plt
import sys

# ---------- Helper functions ----------

DATE_FORMAT_CANDIDATES = [
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d %b %Y",
    "%d %B %Y",
]

def parse_date(date_str):
    """Try multiple date formats to parse a date string into a date object."""
    date_str = date_str.strip()
    for fmt in DATE_FORMAT_CANDIDATES:
        try:
            return datetime.strptime(date_str, fmt).date()
        except Exception:
            continue
    # Try a last-ditch attempt: parse ISO
    try:
        return datetime.fromisoformat(date_str).date()
    except Exception:
        raise ValueError(f"Unrecognized date format: '{date_str}'")

def detect_columns(header):
    """Return probable (date_col, units_col) names from header list."""
    header_lower = [h.strip().lower() for h in header]
    date_col = None
    units_col = None
    for i, h in enumerate(header_lower):
        if any(k in h for k in ("date", "day")) and date_col is None:
            date_col = i
        if any(k in h for k in ("unit", "consump", "consumption", "kwh", "usage")) and units_col is None:
            units_col = i
    return date_col, units_col

def load_csv_file(path):
    """Load a single CSV file. Returns list of (date, units) tuples."""
    rows = []
    if not os.path.exists(path):
        raise FileNotFoundError(f"File not found: {path}")
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            return rows  # empty file
        date_idx, units_idx = detect_columns(header)
        if date_idx is None or units_idx is None:
            # try reading as if first column is date and second column is units
            date_idx = date_idx if date_idx is not None else 0
            units_idx = units_idx if units_idx is not None else 1

        # If header names look numeric, it's probably actual data; try to parse header row as data
        # But we already consumed header; if header is data we should attempt to parse it if it looks like data.
        def try_parse_row(r, rownum):
            # protect against short rows
            if len(r) <= max(date_idx, units_idx):
                return None
            date_raw = r[date_idx].strip()
            units_raw = r[units_idx].strip()
            # skip empty lines
            if date_raw == "" or units_raw == "":
                return None
            try:
                d = parse_date(date_raw)
            except Exception:
                # sometimes header row contains text - skip it
                return None
            try:
                units = float(units_raw)
            except Exception:
                # Try to remove units like 'kWh' or commas
                cleaned = units_raw.lower().replace("kwh", "").replace(",", "").strip()
                try:
                    units = float(cleaned)
                except Exception:
                    print(f"Warning: could not parse units on row {rownum} in {path}: '{units_raw}'", file=sys.stderr)
                    return None
            return (d, units)

        # try parse header as data row (some CSVs have no header)
        possible_first = try_parse_row(header, rownum=1)
        if possible_first is not None:
            rows.append(possible_first)

        rownum = 2
        for r in reader:
            parsed = try_parse_row(r, rownum=rownum)
            if parsed:
                rows.append(parsed)
            rownum += 1

    return rows

def combine_data(list_of_files):
    """Load all files and combine into single list of (date, units)."""
    combined = []
    for path in list_of_files:
        path = path.strip()
        if not path:
            continue
        try:
            file_rows = load_csv_file(path)
            combined.extend(file_rows)
            print(f"Loaded {len(file_rows)} valid rows from '{path}'")
        except Exception as e:
            print(f"Error loading '{path}': {e}", file=sys.stderr)
    # remove duplicates (same date + units) and sort by date
    unique = {}
    for d, u in combined:
        # if same date appears multiple times (e.g., multiple readings), keep sum or last? We'll sum readings by date.
        if d in unique:
            unique[d] += u
        else:
            unique[d] = u
    sorted_items = sorted(unique.items(), key=lambda x: x[0])
    return sorted_items  # list of (date, units)

def compute_analysis(data):
    """
    data: list of (date, units) sorted by date
    Returns: dict with totals, monthly totals (OrderedDict), min/max, average
    """
    result = {}
    if not data:
        result.update({
            "total_units": 0.0,
            "daily_count": 0,
            "average_daily": 0.0,
            "min_daily": None,
            "max_daily": None,
            "monthly_totals": OrderedDict()
        })
        return result

    total_units = sum(u for _, u in data)
    daily_count = len(data)
    average_daily = total_units / daily_count if daily_count else 0.0
    min_daily = min(data, key=lambda x: x[1])
    max_daily = max(data, key=lambda x: x[1])

    monthly = defaultdict(float)
    for d, u in data:
        key = d.strftime("%Y-%m")  # e.g., 2025-12
        monthly[key] += u

    # keep monthly totals in chronological order
    monthly_ordered = OrderedDict(sorted(monthly.items(), key=lambda x: x[0]))

    result.update({
        "total_units": total_units,
        "daily_count": daily_count,
        "average_daily": average_daily,
        "min_daily": min_daily,
        "max_daily": max_daily,
        "monthly_totals": monthly_ordered
    })
    return result

def export_processed_data(data, filename="electricity_summary_output.csv"):
    """Export combined daily data to CSV with columns Date,Units."""
    with open(filename, "w", newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Date", "Units"])
        for d, u in data:
            writer.writerow([d.isoformat(), f"{u:.3f}"])
    print(f"Processed daily data exported to '{filename}'")

def export_summary_report(analysis, filename_txt="electricity_summary_report.txt", filename_csv="electricity_summary_report.csv"):
    """Write a human-readable text report and a CSV summary for monthly totals."""
    with open(filename_txt, "w", encoding='utf-8') as f:
        f.write("Electricity Usage Summary Report\n")
        f.write("="*36 + "\n")
        f.write(f"Total units consumed: {analysis['total_units']:.3f}\n")
        f.write(f"Number of days recorded: {analysis['daily_count']}\n")
        f.write(f"Average daily consumption: {analysis['average_daily']:.3f}\n")
        if analysis['min_daily']:
            f.write(f"Minimum daily usage: {analysis['min_daily'][1]:.3f} on {analysis['min_daily'][0].isoformat()}\n")
        if analysis['max_daily']:
            f.write(f"Maximum daily usage: {analysis['max_daily'][1]:.3f} on {analysis['max_daily'][0].isoformat()}\n")
        f.write("\nMonthly totals:\n")
        for m, tot in analysis['monthly_totals'].items():
            f.write(f"  {m}: {tot:.3f}\n")
    print(f"Text summary exported to '{filename_txt}'")

    # Write CSV summary with monthly totals
    with open(filename_csv, "w", newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Month", "Total Units"])
        for m, tot in analysis['monthly_totals'].items():
            writer.writerow([m, f"{tot:.3f}"])
    print(f"CSV summary exported to '{filename_csv}'")

def plot_usage_trend(data, filename="usage_plot.png", show_plot=True):
    """Plot a line chart of date vs units and save it."""
    if not data:
        print("No data to plot.")
        return
    dates = [d for d, _ in data]
    units = [u for _, u in data]

    plt.figure(figsize=(10, 5))
    plt.plot(dates, units, marker='o', linewidth=1)
    plt.title("Household Electricity Usage Trend")
    plt.xlabel("Date")
    plt.ylabel("Units Consumed")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig(filename)
    print(f"Plot saved as '{filename}'")
    if show_plot:
        plt.show()
    plt.close()

# ---------- Main menu / dashboard ----------

def print_welcome():
    print("\n" + "="*48)
    print(" Welcome to the Electricity Use Summary Dashboard ")
    print("="*48 + "\n")

def print_menu():
    print("\nMenu:")
    print("1. Load electricity data from CSV files")
    print("2. View usage analysis")
    print("3. Plot usage trend")
    print("4. Export results")
    print("5. Exit")

def input_file_paths():
    print("\nEnter paths to CSV files (comma-separated). Example:")
    print("  month1.csv, month2.csv, month3.csv")
    raw = input("Files: ").strip()
    files = [p.strip().strip('"').strip("'") for p in raw.split(",") if p.strip()]
    return files

def main_loop():
    combined_data = []  # list of (date, units)
    analysis = None
    while True:
        print_welcome()
        print_menu()
        choice = input("\nChoose an option (1-5): ").strip()
        if choice == "1":
            print("\nLoading CSV files...")
            files = input_file_paths()
            if not files:
                print("No files provided.")
                continue
            combined_data = combine_data(files)
            if combined_data:
                print(f"Combined {len(combined_data)} unique daily records.")
            else:
                print("No valid records were loaded from the provided files.")
            # update analysis
            analysis = compute_analysis(combined_data)
            input("\nPress Enter to return to menu...")

        elif choice == "2":
            if not combined_data:
                print("\nNo data loaded yet. Please load CSV files first (option 1).")
                input("\nPress Enter to return to menu...")
                continue
            analysis = compute_analysis(combined_data)
            print("\n--- Usage Analysis ---")
            print(f"Total units consumed: {analysis['total_units']:.3f}")
            print(f"Days recorded: {analysis['daily_count']}")
            print(f"Average daily consumption: {analysis['average_daily']:.3f}")
            if analysis['min_daily']:
                dmin, umin = analysis['min_daily']
                print(f"Minimum daily usage: {umin:.3f} on {dmin.isoformat()}")
            if analysis['max_daily']:
                dmax, umax = analysis['max_daily']
                print(f"Maximum daily usage: {umax:.3f} on {dmax.isoformat()}")

            print("\nMonthly totals:")
            for m, tot in analysis['monthly_totals'].items():
                print(f"  {m}: {tot:.3f}")

            input("\nPress Enter to return to menu...")

        elif choice == "3":
            if not combined_data:
                print("\nNo data loaded yet. Please load CSV files first (option 1).")
                input("\nPress Enter to return to menu...")
                continue
            # Ask whether to display the plot window or only save
            save_only = input("Show plot window as well as save? (Y/n): ").strip().lower()
            show_plot = (save_only != "n")
            plot_usage_trend(combined_data, filename="usage_plot.png", show_plot=show_plot)
            input("\nPress Enter to return to menu...")

        elif choice == "4":
            if not combined_data:
                print("\nNo data loaded yet. Please load CSV files first (option 1).")
                input("\nPress Enter to return to menu...")
                continue
            # Export processed data and summary
            export_processed_data(combined_data, filename="electricity_summary_output.csv")
            analysis = compute_analysis(combined_data)
            export_summary_report(analysis, filename_txt="electricity_summary_report.txt", filename_csv="electricity_summary_report.csv")
            print("\nExports complete: electricity_summary_output.csv, electricity_summary_report.txt, electricity_summary_report.csv")
            input("\nPress Enter to return to menu...")

        elif choice == "5":
            print("\nExiting. Goodbye!")
            break
        else:
            print("Invalid choice. Please enter 1-5.")
            input("\nPress Enter to return to menu...")

if __name__ == "__main__":
    try:
        main_loop()
    except KeyboardInterrupt:
        print("\nInterrupted by user. Exiting.")
