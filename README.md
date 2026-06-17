# QueryMind — Natural Language to MySQL

Convert plain English to MySQL queries using **NVIDIA NIM (Llama 3.3 70B)**,
with dry-run preview, self-healing retry, and a Streamlit UI.

> "Show me all users from India who placed more than one order"
> → generates SQL → previews impact → executes on confirmation

---

## Features

- **Natural Language to SQL** — powered by NVIDIA NIM (Llama 3.3 70B Instruct)
- **Live Schema Introspection** — reads your actual MySQL schema via INFORMATION_SCHEMA, zero manual DDL
- **Dry Run Preview** — shows exactly which rows will be affected before any destructive query runs
- **All Query Types** — SELECT, INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE
- **Self-Healing Retry** — if generated SQL fails, LLM automatically fixes and re-executes
- **Human-in-the-Loop** — nothing executes without user confirmation
- **Query History Logging** — every query logged to MySQL with latency, success/failure, rows affected
- **100% Benchmark Accuracy** — evaluated on 20-query test suite across all query types
- **Streamlit UI** — dark-themed interface with schema sidebar, query history, and result table

---

## Architecture

User Question (plain English)

│

▼

Streamlit UI

│

▼

FastAPI Backend

│

├──► MySQL INFORMATION_SCHEMA ← live schema introspection

│

├──► NVIDIA NIM API (Llama 3.3 70B) ← SQL generation

│ │

│ ▼

│ Generated SQL

│ │

├──► Dry Run Preview ← safe read-only preview of impact

│ │

│ User Confirms

│ │

├──► Execute SQL ──► Success → Results

│ │

│ └──► Failure → LLM Auto-Fix → Retry

│

└──► query_logs table ← every query logged

---

## Project Structure

QueryMind/

├── app/

│ ├── main.py # FastAPI routes (/generate, /dryrun, /execute, /logs)

│ ├── llm.py # NVIDIA NIM integration + self-healing retry

│ ├── database.py # MySQL pool, schema introspection, dry-run, logging

│ ├── models.py # Pydantic request/response models

│ └── config.py # Settings loaded from .env

├── tests/

│ ├── test_api.py # API smoke tests

│ └── evaluation.py # 20-query accuracy benchmark

├── streamlit_app.py # Streamlit frontend

├── .env.example

├── requirements.txt

└── README.md

---

## API Endpoints

| Method | Endpoint    | Description                                |
| ------ | ----------- | ------------------------------------------ |
| GET    | `/health`   | DB connectivity + model info               |
| GET    | `/schema`   | All tables and columns from connected DB   |
| POST   | `/generate` | Convert question to SQL (no execution)     |
| POST   | `/dryrun`   | Safe preview of query impact               |
| POST   | `/execute`  | Execute confirmed SQL with auto-retry      |
| GET    | `/logs`     | Recent query history with latency + status |

---

## 4-Step Query Flow

Step 1 — Generate SQL type question → LLM writes SQL

Step 2 — Preview Impact dry run shows affected rows safely

Step 3 — Confirm user approves before anything runs

Step 4 — Results output shown with latency + row count

---

## Setup

### 1. Get NVIDIA API Key

- Go to [build.nvidia.com](https://build.nvidia.com)
- Search **Llama 3.3 70B Instruct** → **Get API Key**
- Free tier is enough to build and test

### 2. Install MySQL

- Download [MySQL Community Server](https://dev.mysql.com/downloads/mysql/)
- Setup type: **Server only**
- Note your root password

### 3. Clone and install

```bash
git clone https://github.com/YOURUSERNAME/querymind.git
cd querymind

python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Mac/Linux

pip install -r requirements.txt
```

### 4. Configure environment

```bash
cp .env.example .env
```

```env
NVIDIA_API_KEY=nvapi-xxxxxxxxxxxxxxxxxxxxxxxxxxxx

DB_HOST=localhost
DB_PORT=3306
DB_NAME=sql_query_gen
DB_USER=root
DB_PASSWORD=your_mysql_password
```

### 5. Create database

```bash
mysql -u root -p
```

```sql
CREATE DATABASE sql_query_gen;
USE sql_query_gen;

CREATE TABLE users (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(100), email VARCHAR(150),
  country VARCHAR(80),
  plan ENUM('free','pro','enterprise'),
  created_at DATETIME DEFAULT NOW(),
  is_active BOOLEAN DEFAULT TRUE
);

CREATE TABLE orders (
  id INT PRIMARY KEY AUTO_INCREMENT,
  user_id INT REFERENCES users(id),
  total DECIMAL(10,2),
  status ENUM('pending','paid','shipped','cancelled'),
  created_at DATETIME DEFAULT NOW()
);

CREATE TABLE products (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(200), price DECIMAL(10,2),
  category VARCHAR(100), stock INT DEFAULT 0
);

CREATE TABLE query_logs (
  id INT PRIMARY KEY AUTO_INCREMENT,
  question TEXT, generated_sql TEXT,
  query_type VARCHAR(20), executed BOOLEAN DEFAULT FALSE,
  success BOOLEAN, error_msg TEXT,
  rows_affected INT, latency_ms FLOAT,
  created_at DATETIME DEFAULT NOW()
);
EXIT;
```

### 6. Run the app

**Terminal 1 — FastAPI backend:**

```bash
uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Streamlit frontend:**

```bash
streamlit run streamlit_app.py
```

Open **http://localhost:8501**

---

## Running the Benchmark

```bash
python tests/evaluation.py
```

═══════════════════════════════════════════════════

RESULTS SUMMARY

═══════════════════════════════════════════════════

Execution Accuracy : 20/20 = 100.0%

Query Type Accuracy: 20/20 = 100.0%

Avg Latency : 6628.9ms

═══════════════════════════════════════════════════

---

## Tech Stack

| Layer       | Technology                          |
| ----------- | ----------------------------------- |
| LLM         | NVIDIA NIM — Llama 3.3 70B Instruct |
| Backend     | FastAPI + Uvicorn                   |
| Frontend    | Streamlit                           |
| Database    | MySQL 8.0                           |
| DB Driver   | mysql-connector-python              |
| HTTP Client | httpx                               |
| Config      | pydantic-settings                   |

---
