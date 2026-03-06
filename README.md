# ERP to Luminovo Stock Sync

A robust, deployment-ready integration script that synchronizes stock levels from an ERP system to Luminovo. Designed to handle real-world data quality issues and run reliably as a daily scheduled task.

## Features

- **Data validation & cleaning** — Handles missing fields, duplicates, comma/dot number formatting, empty rows, and header artifacts. Logs warnings, skips invalid rows, never crashes.
- **Error handling & retries** — Automatic retries for timeouts, rate limits (429), and server errors (5xx) with configurable backoff.
- **Logging** — Writes logs to a file for post-run diagnosis.
- **Configuration** — All settings via environment variables or `.env`; no hardcoded secrets.
- **Scheduling** — Ready for Windows Task Scheduler (or cron on Linux).

## Requirements

- Python 3.10+
- Access to the ERP export file (Excel `.xlsx` or CSV)
- Luminovo API token

## Quick Start

### 1. Clone or copy the repository

```bash
git clone <repo-url> erp-luminovo-sync
cd erp-luminovo-sync
```

### 2. Create virtual environment and install dependencies

```bash
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate   # Linux/macOS

pip install -r requirements.txt
```

### 3. Configure

Copy `.env.example` to `.env` and fill in required values:

```bash
copy .env.example .env   # Windows
# cp .env.example .env   # Linux/macOS
```

Edit `.env`:

```env
LUMINOVO_API_TOKEN=your_api_token_here
INPUT_FILE_PATH=C:\path\to\erp\export\Availability.xlsx
```

### 4. Run manually

```bash
python -m erp_luminovo_sync.main
```

Or use the launcher scripts:

```bash
.\run_sync.bat       # Windows CMD
.\run_sync.ps1       # Windows PowerShell
```

## Configuration Reference

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `LUMINOVO_API_TOKEN` | Yes | — | Luminovo API token |
| `INPUT_FILE_PATH` | Yes | — | Full path to ERP export (Excel or CSV) |
| `LOG_FILE_PATH` | No | `logs/sync.log` | Log file path (use absolute path for scheduled tasks) |
| `LUMINOVO_API_BASE_URL` | No | `https://api.luminovo.com` | API base URL |
| `LUMINOVO_USE_TOKEN_DIRECTLY` | No | `false` | Set `true` if token is Bearer token (skip /token exchange) |
| `COLUMN_MAPPING_FILE` | No | `column_mapping.json` | Path to JSON file mapping ERP column names |
| `SUPPLIER_TYPE` | No | `Internal` | `Internal` or `External` |
| `SUPPLIER_NAME` | No | `Main Warehouse` | Inventory site / supplier name |
| `SUPPLIER_NUMBER` | No | — | Supplier number (if applicable) |
| `CURRENCY` | No | `EUR` | Currency for prices |
| `IMPORT_CONTEXT` | No | `ERP Daily Sync` | Context string for Luminovo |
| `MAX_RETRIES` | No | `3` | API retry count |
| `RETRY_DELAY_SECONDS` | No | `2.0` | Base delay between retries |
| `REQUEST_TIMEOUT_SECONDS` | No | `30` | HTTP timeout |
| `BATCH_SIZE` | No | `100` | Offers per API request |
| `LOG_LEVEL` | No | `INFO` | Logging level |

## Deploying on Windows Server

### Option A: Task Scheduler (recommended)

1. **Create a scheduled task**
   - Open Task Scheduler
   - Create Basic Task → Name: "Luminovo Stock Sync"
   - Trigger: Daily, e.g. 6:00 AM
   - Action: Start a program
   - Program: `powershell.exe`
   - Arguments: `-ExecutionPolicy Bypass -File "C:\path\to\erp-luminovo-sync\run_sync.ps1"`
   - Start in: `C:\path\to\erp-luminovo-sync`

2. **Set environment variables for the task**
   - `run_sync.ps1` automatically loads `.env` from the project directory if it exists.
   - Alternatively, set `LUMINOVO_API_TOKEN` and `INPUT_FILE_PATH` as system/user environment variables.

3. **Use the provided XML template**
   - Edit `schedule_windows.xml`: replace `C:\path\to\erp-luminovo-sync` with your actual path
   - Import: `schtasks /create /tn "LuminovoStockSync" /xml schedule_windows.xml`

### Option B: Batch file + Task Scheduler

1. Create a wrapper `run_sync_with_env.bat` that sets variables and calls `run_sync.bat`:

```batch
@echo off
set LUMINOVO_API_TOKEN=your_token
set INPUT_FILE_PATH=C:\erp\export\Availability.xlsx
call run_sync.bat
```

2. Schedule this batch file instead (avoid storing secrets in the task XML).

## Troubleshooting

### "Required environment variable X is not set"
- Ensure `.env` exists and contains the variable, or set it in the environment.
- For Task Scheduler, the task runs in a minimal environment; set variables in the task action or use a wrapper script.

### "Input file not found"
- Use an absolute path for `INPUT_FILE_PATH`.
- Ensure the ERP export runs before the sync (schedule sync after the export).

### "No valid records to sync"
- Check column names in `column_mapping.json` — ensure they match your ERP export headers.
- Inspect the log file for "invalid" or "skipped" messages.
- Verify the file has data (not just headers).

### API errors (401, 403)
- Verify `LUMINOVO_API_TOKEN` is correct.
- If using `LUMINOVO_USE_TOKEN_DIRECTLY=true`, ensure the token is a valid Bearer token.

### API errors (429)
- Rate limited. The script retries with backoff. Reduce `BATCH_SIZE` if it persists.

### Timeouts
- Increase `REQUEST_TIMEOUT_SECONDS`.
- Check network connectivity to `api.luminovo.com`.

### Logs location
- Default: `logs/sync.log` (relative to project root).
- For scheduled tasks, set `LOG_FILE_PATH` to an absolute path, e.g. `C:\logs\luminovo_sync.log`.

## Adapting for a Different Customer

1. **Column mapping** — If the ERP uses different column names, edit `column_mapping.json`:
   ```json
   {
     "available_stock": "Qty Available",
     "total_stock": "Total Qty",
     "unit_price": "Price",
     "internal_part_number": "SKU"
   }
   ```

2. **Multiple inventory sites** — Use `SUPPLIER_NUMBER` or `INVENTORY_SITE` to distinguish sites. For multiple sites, you may need to run separate sync jobs with different configs or extend the script to support multiple files/sites.

3. **External suppliers** — Set `SUPPLIER_TYPE=External` and provide `SUPPLIER_NUMBER` or `SUPPLIER_NAME`.

4. **Currency** — Set `CURRENCY=USD` (or other supported currency).

5. **Import context** — Set `IMPORT_CONTEXT=CustomerXYZ ERP` to identify the source in Luminovo.

## Data Quality Handling

The script handles:

| Issue | Behavior |
|-------|----------|
| Missing required fields | Log warning, skip row |
| Duplicate rows (same IPN) | Keep first, skip rest, log warning |
| Comma vs dot in numbers | Normalize (e.g. `1,234.56` → `1234.56`) |
| Empty rows | Skip silently |
| Header artifact rows | Skip, log warning |
| Invalid numbers (negative, non-numeric) | Skip row, log warning |

## Project Structure

```
erp-luminovo-sync/
├── erp_luminovo_sync/     # Python package
│   ├── __init__.py
│   ├── main.py
│   ├── config.py          # Configuration loading
│   ├── data_processor.py  # Validation & cleaning
│   ├── luminovo_client.py # API client with retries
│   ├── transform.py       # ERP → Luminovo format
│   └── sync.py            # Main orchestration
├── column_mapping.json    # ERP column name mapping
├── .env.example           # Config template
├── requirements.txt
├── README.md
├── run_sync.bat           # Windows CMD launcher
├── run_sync.ps1           # PowerShell launcher
└── schedule_windows.xml   # Task Scheduler template
```

## License

Proprietary — Luminovo integration package.
