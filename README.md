# 🌫️ HAWA MODE

## Breathe Less Smog on Every Route — Exposure-Aware Navigation Built on AWS

<p align="center">
  <b>WINTER HACKS — EVENT 03 · BHARAT BUILDS TOUR</b>
  <br/>
  <b>WeMakeDevs × AWS Builder Center</b>
  <br/><br/>
  <sub>Health-Aware Routing • Pollution Exposure Optimization • Serverless AWS Infrastructure</sub>
</p>

<p align="center">
  <a href="https://hawa-mode.amplify.app/">
    <img src="https://img.shields.io/badge/Live%20Demo-AWS%20Amplify-FF9900?style=for-the-badge&logo=awsamplify&logoColor=white" alt="Live Demo"/>
  </a>
  <img src="https://img.shields.io/badge/AWS-Lambda%20%7C%20API%20Gateway-232F3E?style=for-the-badge&logo=amazonaws&logoColor=white" alt="AWS"/>
  <img src="https://img.shields.io/badge/Amazon-S3%20%7C%20DynamoDB%20%7C%20EventBridge-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white" alt="AWS Storage & Events"/>
  <img src="https://img.shields.io/badge/Amazon-Bedrock%20%7C%20Polly-00A4A6?style=for-the-badge&logo=amazonaws&logoColor=white" alt="Bedrock and Polly"/>
  <img src="https://img.shields.io/badge/Python-ML%20%7C%20DSA-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Leaflet-Interactive%20Maps-199900?style=for-the-badge&logo=leaflet&logoColor=white" alt="Leaflet"/>
  <img src="https://img.shields.io/badge/Data-OSM%20%7C%20Open--Meteo%20%7C%20CPCB-111111?style=for-the-badge" alt="Datasets"/>
</p>

<p align="center">
  <a href="https://hawa-mode.amplify.app/"><b>Live App</b></a> •
  <a href="https://github.com/tejaswee-06/Hawa_Mode"><b>GitHub Repository</b></a>
</p>

---

# 🏆 Competition

## WINTER HACKS — BHARAT BUILDS TOUR (EVENT 03)

**Organizers:** WeMakeDevs × AWS Builder Center

**Theme:** Build for Winter, Run It on AWS

**Dates:** December 17–20, 2026

**Team:** TWOPOINTERS (`TKDKVG`)

### Team Members

- **Tejaswee Premchand Rajput** (`@tejaswee_08`) — Team Lead
- **Rahul Sharma** (`@rahul_24`) — Team Member
- **Sohana Pilli** (`@sohana_9`) — Team Member

---

# 🚨 The Problem

Standard navigation apps optimize for a single number: **minutes to destination**.

During winter smog and peak traffic hours, that creates a blind spot for commuters:

- The shortest road often cuts through congested corridors with elevated PM2.5 levels.
- Checking a single city-wide AQI number fails to capture street-level exposure differences along a trip.
- Commuters cannot easily compare how much extra travel time buys meaningfully cleaner air.
- Departure timing is treated as fixed, even when shifting a trip window lowers cumulative pollution exposure.
- Drivers and two-wheeler riders cannot safely read dense maps or air-quality charts while on the move.
- Many green-route claims lack reproducible simulations showing how routes compare across multiple trips.

The fundamental question is:

> **How do we help commuters reach their destination while minimizing estimated PM2.5 inhalation—without forcing them to decode air-quality data themselves?**

---

# 💡 Our Solution

**Hawa Mode** is a serverless, health-aware navigation platform built around one principle:

> **The fastest route is not always the safest route to breathe.**

Hawa Mode combines:

- 🗺️ Interactive Leaflet route comparison (fastest vs cleanest)
- 🧭 Exposure-weighted A* pathfinding over real street graphs
- 📍 Inverse Distance Weighting (IDW) spatial air-quality interpolation
- ⏱️ Sliding window departure-time optimization
- 🧠 ML-assisted PM2.5 prediction workflows (Python `.py` and `.ipynb`)
- 💬 Natural-language route advisories via Amazon Bedrock
- 🎙️ Hands-free voice briefings via Amazon Polly
- ☁️ Fully serverless AWS backend (Lambda, API Gateway, S3, DynamoDB, EventBridge)
- ⚡ Automated forecast ingestion and TTL-backed air-quality caching
- 🌐 Real geospatial and environmental datasets (OpenStreetMap, Open-Meteo, CPCB)
- 📊 Reproducible 100-route simulation benchmark for transparency
- 🚀 Hosted live on AWS Amplify

The platform is organized into two cleanly separated layers:

```text
                    HAWA MODE
                        │
          ┌─────────────┴─────────────┐
          │                           │
          ▼                           ▼
   COMMUTER INTERFACE        SERVERLESS AWS CORE
  Map, Trade-off & Voice     Routing, ML & Data Cache
```

---

# 🎯 Core Principle

Hawa Mode does not stop at showing a raw AQI badge on a screen.

Instead:

```text
INGEST
   ↓
CACHE
   ↓
INTERPOLATE
   ↓
PREDICT
   ↓
SCORE
   ↓
ROUTE
   ↓
EXPLAIN & SPEAK
   ↓
BENCHMARK
```

The deterministic graph engine computes the route and exposure score.

The ML and data layer supplies real environmental estimates.

The GenAI and voice layer translates those outputs into plain-language guidance.

---

# 🗺️ Commuter Experience

Hawa Mode presents route trade-offs and pollution exposure clearly inside an interactive map interface built for Mumbai commuters (with extensible intercity/interstate routing scope).

## Commuter Journey

```text
OPEN HAWA MODE
      ↓
PICK ORIGIN & DESTINATION
      ↓
SELECT DEPARTURE WINDOW
      ↓
FETCH CACHED AQI & FORECASTS
      ↓
RUN WEIGHTED A* ROUTING
      ↓
COMPARE FASTEST VS CLEANEST
      ↓
REVIEW PM2.5 EXPOSURE SCORE
      ↓
LISTEN TO VOICE BRIEFING (POLLY)
      ↓
READ NATURAL-LANGUAGE ADVISORY (BEDROCK)
      ↓
START TRIP
```

### Key Commuter Features

- Interactive **Leaflet** map displaying **fastest** and **cleanest** routes side by side
- Estimated **PM2.5 inhalation / exposure scoring** across each route option
- **Departure time window** suggestions powered by a sliding window algorithm
- **Hands-free voice navigation briefings** generated with Amazon Polly
- **Plain-language route advisories** powered by Amazon Bedrock
- Live deployment accessible directly at **[hawa-mode.amplify.app](https://hawa-mode.amplify.app/)**

---

# 🧭 Exposure-Aware Routing Engine

Standard shortest-path algorithms treat every road edge purely by distance or travel time.

Hawa Mode uses **Weighted A\*** over **OpenStreetMap** road graphs stored in **Amazon S3**, balancing travel duration against estimated PM2.5 exposure along each segment:

```text
ORIGIN & DESTINATION
        ↓
LOAD ROAD GRAPH (S3)
        ↓
ATTACH SEGMENT PM2.5 WEIGHTS
        ↓
WEIGHTED A* SEARCH
        │
        ├── Fastest Route (Time-Prioritized)
        └── Cleanest Route (Exposure-Prioritized)
        ↓
EXPOSURE & TIME COMPARISON
```

This keeps route computation fast, deterministic, and inspectable—never leaving pathfinding to an LLM.

---

# 📍 Spatial AQI Interpolation

Monitoring stations are sparse compared to the density of city roads.

Hawa Mode applies **Inverse Distance Weighting (IDW)** to estimate pollution levels between monitoring points using real **CPCB** monitoring records and **Open-Meteo** air-quality forecasts:

```text
CPCB RECORDS + OPEN-METEO FORECASTS
               ↓
   DISTANCE-WEIGHTED INTERPOLATION (IDW)
               ↓
   ESTIMATED PM2.5 ACROSS ROAD EDGES
               ↓
   ROUTE EXPOSURE SCORING
```

Closer readings carry greater weight, producing continuous spatial estimates across corridors without requiring a physical sensor on every street.

---

# ⏱️ Optimal Departure Window

Leaving 30–60 minutes earlier or later can shift a commuter away from peak PM2.5 concentrations.

Hawa Mode uses a **sliding window algorithm** across cached forecast intervals to surface lower-exposure departure windows:

```text
FORECAST TIME SERIES (OPEN-METEO)
               ↓
      SLIDING WINDOW SCAN
               ↓
   LOWEST CUMULATIVE EXPOSURE
               ↓
  RECOMMENDED DEPARTURE WINDOW
```

---

# 🧠 ML & GenAI Advisory Layer

Hawa Mode separates numerical prediction, deterministic routing, and natural-language communication:

```text
ENVIRONMENTAL & STATION DATA
             ↓
   PM2.5 PREDICTION ML MODELS
             ↓
  EXPOSURE & ROUTE SCORING (LAMBDA)
             │
             ├──────────────────────────┐
             ▼                          ▼
     AMAZON BEDROCK                AMAZON POLLY
 Plain-Language Advisory     Hands-Free Voice Briefing
```

- **ML Models (Python / Jupyter Notebooks):** Assist PM2.5 prediction workflows alongside real Open-Meteo forecasts and CPCB monitoring records.
- **Amazon Bedrock:** Turns structured route comparison and exposure data into concise, readable commuter advisories.
- **Amazon Polly:** Converts route briefings into hands-free audio guidance so commuters do not have to stare at a screen.

Because routing and exposure scoring remain deterministic in Python/Lambda, Bedrock and Polly strictly **explain** verified outputs rather than inventing paths or numbers.

---

# 📊 Reproducible Benchmark Suite

Instead of relying on hand-picked screenshots, Hawa Mode includes a reproducible **100-route simulation benchmark** designed for backend transparency:

```text
100 SIMULATED OD PAIRS
          ↓
  FASTEST ROUTE (BASELINE)
          vs
  CLEANEST ROUTE (HAWA MODE)
          ↓
  TIME vs EXPOSURE COMPARISON
          ↓
  REPRODUCIBLE AUDIT LOGS
```

This keeps evaluation grounded in repeatable runs across the same underlying graph and air-quality snapshots.

---

# 🗂️ Real Datasets

Hawa Mode builds on real public geospatial and environmental data rather than synthetic mock tables:

| Dataset | Purpose |
| :--- | :--- |
| **OpenStreetMap (OSM)** | Road network topology and street graphs stored on Amazon S3 |
| **Open-Meteo** | Hourly air-quality and AQI forecasts ingested automatically and cached in DynamoDB |
| **CPCB Records** | Ground-level monitoring station records supporting interpolation and ML workflows |

---

# ☁️ AWS Architecture & Service Roles

Every core piece of Hawa Mode maps directly to a serverless AWS service:

| AWS Service | Role in Hawa Mode |
| :--- | :--- |
| **AWS Amplify** | Hosts the live interactive frontend (`https://hawa-mode.amplify.app/`) |
| **Amazon API Gateway** | Exposes and routes client requests to serverless backend functions |
| **AWS Lambda** | Runs Python Weighted A* routing, IDW weighting, sliding window analysis, and exposure scoring |
| **Amazon S3** | Stores geospatial OpenStreetMap street/road graph artifacts |
| **Amazon DynamoDB** | Caches air-quality and Open-Meteo forecast snapshots with TTL expiration |
| **Amazon EventBridge** | Schedules automated ingestion jobs to keep cached forecasts fresh |
| **Amazon Bedrock** | Powers the natural-language commuter advisory layer |
| **Amazon Polly** | Synthesizes hands-free voice navigation route briefings |

---

# 🏗️ Overall System Architecture

```mermaid
flowchart TB

    U["Commuter"] --> FE["Hawa Mode Frontend (AWS Amplify + Leaflet)"]
    FE --> APIGW["Amazon API Gateway"]

    APIGW --> ROUTE_L["AWS Lambda: Routing & Exposure Engine"]
    APIGW --> ADV_L["AWS Lambda: Advisory & Voice Orchestrator"]

    EB["Amazon EventBridge (Scheduled Trigger)"] --> ING_L["AWS Lambda: Ingestion Pipeline"]
    OM["Open-Meteo AQI Forecasts"] --> ING_L
    CPCB["CPCB Monitoring Records"] --> ING_L
    ING_L --> DDB["Amazon DynamoDB (TTL Air-Quality Cache)"]

    OSM["OpenStreetMap Road Data"] --> S3["Amazon S3 (Geospatial Street Graphs)"]

    S3 --> ROUTE_L
    DDB --> ROUTE_L
    ML["Python ML Models (PM2.5 Prediction)"] --> ROUTE_L

    ROUTE_L --> ALGO["Weighted A* + IDW + Sliding Window"]
    ALGO --> COMP["Fastest vs Cleanest Route Comparison"]

    COMP --> ADV_L
    ADV_L --> BEDROCK["Amazon Bedrock (Natural-Language Advisory)"]
    ADV_L --> POLLY["Amazon Polly (Hands-Free Voice Briefing)"]

    COMP --> FE
    BEDROCK --> FE
    POLLY --> FE
```

---

# 🔄 End-to-End Hawa Mode Flow

```mermaid
sequenceDiagram

    participant U as Commuter
    participant FE as Amplify Web App (Leaflet)
    participant API as API Gateway
    participant L as AWS Lambda
    participant S3 as Amazon S3
    participant DB as DynamoDB (TTL Cache)
    participant BR as Amazon Bedrock
    participant P as Amazon Polly

    U->>FE: Enter Origin, Destination & Window
    FE->>API: Request Route Comparison
    API->>L: Invoke Routing Handler
    L->>S3: Load Road Graph
    L->>DB: Fetch Cached AQI & Forecast Snapshots
    L->>L: Run IDW, Weighted A* & Sliding Window
    L-->>API: Fastest + Cleanest Routes & Exposure Scores
    L->>BR: Send Structured Route Summary
    BR-->>L: Plain-Language Advisory
    L->>P: Synthesize Route Briefing
    P-->>L: Audio Briefing
    API-->>FE: Return Routes, Advisory & Audio
    FE-->>U: Render Map Comparison & Play Briefing
```

---

# 🛠️ Technology Stack

## Frontend

- Interactive **Leaflet** map interface
- Hosted on **AWS Amplify**

## Backend & Cloud Infrastructure

- **Python**
- **AWS Lambda**
- **Amazon API Gateway**
- **Amazon S3**
- **Amazon DynamoDB** (with TTL expiration)
- **Amazon EventBridge**

## Algorithms & DSA

- **Weighted A\*** search (multi-objective time vs exposure routing)
- **Inverse Distance Weighting (IDW)** spatial interpolation
- **Sliding Window** algorithm for departure-time optimization

## AI / ML & Voice

- Python ML workflows (`.py` scripts and `.ipynb` notebooks) for PM2.5 prediction support
- **Amazon Bedrock** for natural-language commuter advisories
- **Amazon Polly** for hands-free voice route briefings

## Geospatial & Environmental Data

- **OpenStreetMap** road data
- **Open-Meteo** AQI forecasts
- **CPCB** monitoring station records

## Evaluation & Transparency

- Reproducible **100-route simulation benchmark**

---

# 🧱 Logical Project Layers

```text
Hawa_Mode/
├── Frontend (Amplify + Leaflet)       # Map UI, fastest vs cleanest toggle, voice playback
├── Serverless Backend (AWS Lambda)    # API handlers, routing, exposure scoring, ingestion
├── Algorithms & DSA (Python)          # Weighted A*, IDW interpolation, sliding window
├── ML & Notebooks (.py / .ipynb)      # PM2.5 prediction workflows & data preparation
├── Benchmarks & Simulation            # Reproducible 100-route comparison suite
└── AWS Infrastructure & Config        # API Gateway, S3 graphs, DynamoDB TTL, EventBridge
```

---

# 🚀 Getting Started

## Live Deployment

Open the deployed application directly without local setup:

```text
[https://hawa-mode.amplify.app/](https://hawa-mode.amplify.app/)
```

## Run or Explore Locally

### Prerequisites

- Python 3.x (with data science / notebook tooling for `.ipynb` workflows)
- Node.js & npm (for frontend local development)
- An AWS account with permissions for Lambda, API Gateway, S3, DynamoDB, EventBridge, Bedrock, Polly, and Amplify (Free Tier friendly)

### 1. Clone the Repository

```bash
git clone [https://github.com/tejaswee-06/Hawa_Mode.git](https://github.com/tejaswee-06/Hawa_Mode.git)
cd Hawa_Mode
```

### 2. Inspect Repository Modules

Review the repository's `.py` modules, `.ipynb` notebooks, frontend directory, and AWS deployment instructions/config files included in the repo to install the listed Python and Node dependencies.

### 3. Configure AWS Services

Configure your AWS CLI credentials and target region, then provision or connect:

1. **Amazon S3** bucket hosting the OpenStreetMap road graph files
2. **Amazon DynamoDB** table with TTL enabled for caching air-quality snapshots
3. **Amazon EventBridge** rule invoking the scheduled Open-Meteo / CPCB ingestion Lambda
4. **AWS Lambda** functions + **Amazon API Gateway** exposing routing, advisory, and voice endpoints
5. **Amazon Bedrock** and **Amazon Polly** IAM access for the advisory/voice Lambda
6. **AWS Amplify** connected to the frontend build and pointing to your API Gateway endpoint

### 4. Run the Simulation Benchmark

Execute the 100-route benchmark scripts/notebooks in Python to compare baseline fastest routes against Hawa Mode's exposure-aware routes over the same cached snapshot.

---

# ▶️ Demo Workflow

```text
1. Open [https://hawa-mode.amplify.app/](https://hawa-mode.amplify.app/)
        ↓
2. Choose origin and destination on the Leaflet map
        ↓
3. Review cached AQI snapshot & forecast window
        ↓
4. Compute Fastest vs Cleanest routes (Weighted A* + IDW)
        ↓
5. Inspect travel time vs estimated PM2.5 exposure trade-off
        ↓
6. Check sliding-window departure time suggestion
        ↓
7. Read the Amazon Bedrock natural-language advisory
        ↓
8. Play the Amazon Polly hands-free voice briefing
        ↓
9. Cross-check results with the reproducible 100-route benchmark
```

---

# 🏆 What Makes Hawa Mode Different?

Most navigation apps stop at:

```text
FASTEST ETA
```

Hawa Mode goes further:

```text
FASTEST ROUTE
      ↓
HOW MUCH PM2.5 DOES IT EXPOSE YOU TO?
      ↓
IS THERE A CLEANER CORRIDOR NEARBY?
      ↓
DOES LEAVING IN ANOTHER WINDOW HELP?
      ↓
HOW DO WE EXPLAIN IT CLEARLY ON THE MOVE?
      ↓
CAN WE VERIFY THE APPROACH ACROSS 100 ROUTES?
```

The differentiator is not just plotting an AQI marker on a map.

It is **combining deterministic DSA routing, spatial interpolation, real public datasets, serverless AWS scale, and hands-free voice guidance into one commuter-ready system**.

---

# 📊 Hawa Mode's Core Engineering Loop

```mermaid
flowchart TB

    A["Real Air & Road Data (OSM, Open-Meteo, CPCB)"] --> B["Scheduled Ingestion (EventBridge + Lambda)"]
    B --> C["TTL Snapshot Cache (DynamoDB) + Graphs (S3)"]
    C --> D["Spatial Interpolation (IDW) + ML PM2.5 Support"]
    D --> E["Exposure-Weighted A* Routing"]
    E --> F["Sliding Window Departure Optimization"]
    F --> G["Fastest vs Cleanest Comparison (Leaflet)"]
    G --> H["Natural-Language Advisory (Bedrock)"]
    H --> I["Hands-Free Voice Briefing (Polly)"]
    I --> J["100-Route Reproducible Benchmark"]
```

---

# 🎯 Final Vision

Hawa Mode shifts everyday navigation from asking:

> **Which road gets me there in the fewest minutes?**

to asking:

> **Which route and departure window get me there with less pollution inhaled—backed by real data, clear reasoning, and hands-free guidance?**

```text
INGEST
   ↓
INTERPOLATE
   ↓
ROUTE
   ↓
GUIDE
   ↓
SPEAK
   ↓
BENCHMARK
```

## **HAWA MODE**

### **Don't just chase the fastest ETA.**
### **See the air along your route.**
### **Choose the cleaner way home.**

---

<p align="center">
  <b>Built by Team TWOPOINTERS (TKDKVG)</b>
  <br/>
  Tejaswee Premchand Rajput • Rahul Sharma • Sohana Pilli
  <br/><br/>
  <b>WINTER HACKS — BHARAT BUILDS TOUR (EVENT 03)</b>
  <br/>
  In collaboration with AWS Builder Center
</p>
