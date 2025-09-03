# Python Emergency App

Erfasst Arbeitsunfälle/Notfälle, validiert die Eingaben, speichert sie in MySQL und zeigt Dashboards (Verteilung nach Baustellen/Körperteilen, letzte 30 Tage).
UI mit Flask + Jinja + Bootstrap, Validierung mit Pydantic, ORM mit SQLAlchemy, Charts mit Chart.js.

## Features

- Incident-Erfassung (Formular, Pflichtfelder, Plausibilität: kein Datum in der Zukunft).

- Dropdowns aus der DB: Baustelle, Körperteil, Notfallart, Verletzungsgrad.

- „Name Verletzter“ wird automatisch mit „Meldender“ vorbelegt, wenn leer.

- Liste der Meldungen inkl. „Tage seit letztem Vorfall“.

- Dashboards:

    - Pie: Verteilung pro Baustelle

    - Pie: Verteilung nach Körperteil

    - Bar: Meldungen der letzten 30 Tage

- Zeitzonen-handling: Form-Eingaben als Europe/Berlin interpretiert, in der DB als UTC (naiv) gespeichert.

##  Architektur

- Flask (WSGI) für UI, Routing und Jinja-Templates (/, /incidents, /dashboards).

- SQLAlchemy ORM: Tabellen incident, construction_site, body_part, injury_type, severity.

- Pydantic v2 für Request-Validierung (IDs, Datum).

- Chart.js via CDN im Template.


## Quickstart (lokal)

### Voraussetzungen

- Python 3.10+ (entwickelt auf 3.13)
- Zugriff auf MySQL (separate VM/Server)


### 1. Projekt klonen & Umgebung

```powershell
# Windows PowerShell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Umgebungsvariablen setzen

Die App liest die DB-Settings aus Env Vars:
- DB_HOST (IP-Adresse)
- DB_USER (Default: emergency_app)
- DB_PASSWORD

### 3. App starten

```powershell
$env:DB_PASSWORD="***"
$env:DB_HOST="X.X.X.X"
flask --app app.py --debug run
```


## Deployment im Container

In unserem Use Case wurde die App per CI/CD als Container auf einem Openshift Cluster bereitgestellt. Dazu wurden GitLab Pipelines und ArgoCD verwendet.


## MySQL-Datenbank einrichten

### 0. Datenbank anlegen

```bash
CREATE DATABASE IF NOT EXISTS emergency_app CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci; 

# (Optional) create an application user for remote access 
CREATE USER IF NOT EXISTS 'emergency_app'@'%' IDENTIFIED BY 'STRONG_PASSWORD_HERE'; 
GRANT ALL PRIVILEGES ON emergency_app.* TO 'emergency_app'@'%'; 
FLUSH PRIVILEGES;
USE emergency_app;

```

### 1. Lookup Tabellen

```bash
CREATE TABLE IF NOT EXISTS body_part ( id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS injury_type ( id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS severity ( id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL UNIQUE ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 2. Baustellen
```bash
CREATE TABLE IF NOT EXISTS construction_site ( id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(255) NOT NULL, address VARCHAR(255) NULL, bauleiter VARCHAR(255) NULL, KEY idx_construction_site_name (name) ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 3. Incidents Tabelle

```bash
CREATE TABLE IF NOT EXISTS incident ( id INT AUTO_INCREMENT PRIMARY KEY, construction_site_id INT NOT NULL, body_part_id INT NOT NULL, injury_type_id INT NOT NULL, severity_id INT NOT NULL,meldender_name VARCHAR(255) NOT NULL, verletzter_name VARCHAR(255) NULL, beschreibung VARCHAR(2000) NULL, datum DATETIME NOT NULL, 
KEY idx_incident_date (datum), KEY idx_incident_site (construction_site_id), KEY idx_incident_body (body_part_id), KEY idx_incident_injury (injury_type_id), KEY idx_incident_severity (severity_id),
CONSTRAINT fk_incident_site FOREIGN KEY (construction_site_id) REFERENCES construction_site(id) ON UPDATE CASCADE ON DELETE RESTRICT, CONSTRAINT fk_incident_body FOREIGN KEY (body_part_id) REFERENCES body_part(id) ON UPDATE CASCADE ON DELETE RESTRICT, CONSTRAINT fk_incident_injury FOREIGN KEY (injury_type_id) REFERENCES injury_type(id) ON UPDATE CASCADE ON DELETE RESTRICT, CONSTRAINT fk_incident_severity FOREIGN KEY (severity_id) REFERENCES severity(id) ON UPDATE CASCADE ON DELETE RESTRICT ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

### 4. Daten für die Lookup Tabellen

```bash
INSERT INTO body_part (name) VALUES ('Kopf'), ('Hals/Nacken'), ('Schulter'), ('Arm'), ('Rücken'), ('Brustkorb'), ('Bauch'), ('Bein'), ('Fuß/Zehen'), ('mehrere Körperteile'), ('Unbekannt') ON DUPLICATE KEY UPDATE name = VALUES(name);

```


```bash
INSERT INTO injury_type (name) VALUES ('Sturz von Leiter oder Gerüst'), ('Stromunfall / Stromschlag'), ('Schnitt- oder Quetschverletzung'), ('Unfall mit Maschine oder Baufahrzeug'), ('Einsturz / Grabenunfall'), ('Verbrennung / Hitzeeinwirkung'), ('Wetterbedingter Vorfall'), ('Medizinischer Notfall'), ('Arbeitsunfall durch menschliches Fehlverhalten'), ('Anderer Vorfall (bitte beschreiben)') ON DUPLICATE KEY UPDATE name = VALUES(name);
```


```bash
INSERT INTO severity (name) VALUES ('Leicht'), ('Mittel'), ('Schwer') ON DUPLICATE KEY UPDATE name = VALUES(name);
```


```bash
INSERT INTO construction_site (name, address, bauleiter) VALUES ('Projekt Frankfurt', 'Frankfurt, Mainstraße 12', 'Max Mustermann'), ('Neubau Köln', 'Köln, Domstraße 5', 'Anna Beispiel'), ('Sanierung München', 'München, Ludwigstraße 8', 'Peter Beispiel'), ('Erweiterung Berlin', 'Berlin, Alexanderplatz 1', 'Claudia Bau'), ('Umbau Hamburg', 'Hamburg, Hafenstraße 22', 'Hans Müller'), ('Modernisierung Stuttgart', 'Stuttgart, Königstraße 3', 'Sabine Schmidt'), ('Anbau Leipzig', 'Leipzig, Markt 10', 'Tobias Kraus'), ('Projekt Düsseldorf', 'Düsseldorf, Rheinpromenade 7', 'Julia Bauer'), ('Neubau Hannover', 'Hannover, Messeallee 4', 'Michael Braun'), ('Sanierung Bremen', 'Bremen, Am Wall 15', 'Laura Fischer');
```