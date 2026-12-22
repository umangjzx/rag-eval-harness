# AgriLens — AI Assistant for Farmers (MERN Stack)

A full-stack agriculture platform: MongoDB + Express + React (Vite) + Node.js.
Real authentication, real database writes, real computed AI/agronomy logic —
not decorative UI. Features that need an external API (weather, market data,
a trained vision model) go live automatically once you add the relevant key,
and run in a clearly-labeled **DEMO MODE** with realistic fallback data until
you do.

---

## 1. What's actually real vs. demo

| Feature | Status |
|---|---|
| Auth (register/login/JWT), Farm CRUD, Notifications, Chat history, Settings | **Real** — MongoDB-backed, fully working |
| Crop Recommendation, Soil Analysis, Irrigation, Yield Prediction | **Real rule-based engines** (see `server/utils/`) — not ML models, but genuine computed logic against agronomy thresholds. Swap for a trained model without changing the API shape. |
| Disease Detection | **Real CNN** (`server/models/plant_disease_cnn/`, run via ONNX Runtime in `server/utils/diagnosisEngine.js`) — a small MIT-licensed model trained on the 38-class PlantVillage dataset. Its architecture and preprocessing were reverse-engineered from the public checkpoint (no training docs were published), and it was trained on clean lab-background photos, so confidence on real-world "in the wild" photos is often low — the app flags low-confidence results explicitly rather than asserting a diagnosis with false certainty. Falls back to a deterministic mock if the model fails to load. |
| Weather | **Real API** if you set `WEATHER_API_KEY` (OpenWeatherMap). Falls back to labeled demo data otherwise. |
| Market Prices | **Real API** if you set `MARKET_API_KEY` (data.gov.in Agmarknet mandi prices). That resource only exposes the current day's prices, so real daily snapshots accumulate in a `MarketPriceHistory` collection to build real trend charts over time. Falls back to labeled demo data otherwise. |
| Government Schemes | **Real reference data** — 16 major central government schemes (PM-KISAN, PMFBY, KCC, PMKSY, PMMSY, etc.) with accurate eligibility/benefits. Not a live feed: there's no public API for this (myscheme.gov.in's backend requires an internal auth token), and eligibility/benefits are periodically-updated reference info, not time-series data anyway. Always verify details on the official portal before applying. |
| AI Chatbot | **Real rule-based engine** by default; set `ANTHROPIC_API_KEY` or `OPENROUTER_API_KEY` to use a real LLM instead, grounded on your farm + weather data. |

Nothing crashes or shows a blank page when a key is missing — every feature
degrades to demo data instead.

---

## 2. Tech stack

- **Frontend:** React 19 + Vite, React Router, Axios, Recharts, plain CSS (design-token based, dark/light mode)
- **Backend:** Node.js + Express, Mongoose (MongoDB), JWT auth, Multer (image upload)
- **Database:** MongoDB

---

## 3. Project structure

```
Agrilens/
├── server/
│   ├── config/db.js              # Mongo connection (non-blocking on failure)
│   ├── models/                   # User, Farm, ScanResult, FarmMetric,
│   │                              # Notification, ChatMessage, ContactMessage, Newsletter
│   ├── middleware/                # auth (JWT), upload (multer)
│   ├── controllers/               # one per domain (auth, farm, agri, chat, ...)
│   ├── routes/                    # Express routers
│   ├── utils/                     # crop recommendation, soil scoring, irrigation,
│   │                              # yield prediction, weather service, market data,
│   │                              # schemes data, chat engine, diagnosis engine
│   ├── uploads/                   # uploaded crop photos (served at /uploads)
│   ├── server.js                  # app entrypoint
│   └── .env.example
│
├── client/
│   ├── src/
│   │   ├── api/                   # one axios module per backend domain
│   │   ├── context/                # Auth, Theme, Toast
│   │   ├── components/
│   │   │   ├── layout/             # Navbar, Footer, DashboardLayout (sidebar+topbar)
│   │   │   ├── marketing/          # HeroScene (custom SVG illustration)
│   │   │   └── ui/                 # Icon, StatCard, ProtectedRoute
│   │   ├── pages/
│   │   │   ├── Landing.jsx
│   │   │   ├── auth/                Login.jsx, Register.jsx
│   │   │   ├── Onboarding.jsx       farm-setup wizard
│   │   │   └── dashboard/           Overview, MyFarm, CropRecommendation,
│   │   │                            DiseaseDetection, SoilAnalysis, Weather,
│   │   │                            Irrigation, YieldPrediction, Market,
│   │   │                            Schemes, Analytics, Settings, Notifications
│   │   ├── data/content.js         # marketing copy, dropdown options
│   │   ├── App.jsx                 # all routes
│   │   └── main.jsx                # providers + router
│   └── .env.example
│
└── README.md (this file)
```

---

## 4. Prerequisites

- Node.js 18+
- A MongoDB instance — either:
  - **Local:** install MongoDB Community Server and run `mongod`, or
  - **Cloud (recommended, fastest):** a free [MongoDB Atlas](https://www.mongodb.com/atlas) cluster — copy its connection string

---

## 5. Setup

### 5.1 Backend

```bash
cd server
cp .env.example .env
```

Edit `server/.env`:

```env
PORT=5000
NODE_ENV=development

# Point this at your local mongod OR your Atlas connection string
MONGO_URI=mongodb://127.0.0.1:27017/agrilens

# Use a long random string in production
JWT_SECRET=change_this_to_a_long_random_secret
JWT_EXPIRES_IN=7d

CLIENT_URL=http://localhost:5173

# Optional — leave blank to use demo weather data
WEATHER_API_KEY=

# Optional — leave blank to use demo market price data
MARKET_API_KEY=
```

Install and run:

```bash
npm install
npm run dev      # nodemon, auto-restarts on changes
# or: npm start
```

You should see:
```
[server] AgriLens API running on port 5000
[db] MongoDB connected: <host>
```

Verify it's alive: `curl http://localhost:5000/api/health`

### 5.2 Frontend

In a second terminal:

```bash
cd client
cp .env.example .env   # VITE_API_URL=http://localhost:5000/api — edit if your API runs elsewhere
npm install
npm run dev
```

Open the URL Vite prints (usually `http://localhost:5173`).

### 5.3 Try it

1. Go to `/register`, create an account → you're redirected into the **Onboarding wizard**.
2. Complete onboarding → lands you in `/dashboard` with a real farm saved in MongoDB.
3. Try **Disease Detection** (upload a leaf photo — runs the bundled CNN, and falls back to a clearly labelled mock if the model fails to load), **Crop Recommendation**, **Soil Analysis**, **Irrigation**, **Yield Prediction** (all real computed logic), **Weather** (demo unless you set `WEATHER_API_KEY`), **Market**, **Schemes**, **Analytics**, **Settings**, **Notifications**, and the floating **AI Assistant** chat button (available on every dashboard page).

---

## 6. API reference

Base URL: `http://localhost:5000/api`

| Method | Route | Auth | Description |
|---|---|---|---|
| POST | `/auth/register` | – | Create account, returns JWT |
| POST | `/auth/login` | – | Returns JWT |
| GET | `/auth/me` | required | Current user |
| GET/POST | `/farms` | required | List / create farms |
| GET/PUT/DELETE | `/farms/:id` | required | Single farm |
| POST | `/scans` | optional | Upload crop image → diagnosis (multipart `image` field) |
| GET | `/scans/mine` | required | Your scan history |
| POST | `/crop-recommendation` | – | `{ n,p,k,temperature,humidity,ph,rainfall }` |
| POST | `/soil-analysis` | optional | `{ n,p,k,ph,moisture,temperature,organicCarbon }` |
| POST | `/irrigation` | – | `{ crop,soilMoisture,temperature,humidity,rainfallForecastMm,soilType,farmAreaAcres }` |
| POST | `/yield-prediction` | – | `{ crop,farmSizeAcres,soilQuality,rainfallMm,temperature,fertilizerUsageKgPerAcre,irrigationType }` |
| GET | `/weather?city=` | – | Real or demo weather |
| GET | `/market` | – | Real mandi prices if `MARKET_API_KEY` is set, otherwise labelled demo data |
| GET | `/schemes?search=&category=` | – | Government schemes (reference data) |
| POST | `/chat` | optional | `{ message, sessionId, language, farmId }` |
| GET/DELETE | `/chat/:sessionId` | – | History / clear |
| GET | `/notifications` | required | + PUT `/read-all`, PUT `/:id/read`, DELETE `/:id` |
| GET | `/dashboard/overview` | required | Aggregated dashboard payload |
| PUT | `/settings/profile` / `/settings/password` | required | Update account |
| POST | `/contact` | – | Landing page contact form |
| POST | `/newsletter` | – | Newsletter signup |

All error responses are `{ message: "..." }` — no stack traces are ever sent to the client.

---

## 7. Going from demo to production

- **Better disease detection model:** the current model (`server/models/plant_disease_cnn/`) is a small, lightweight CNN — accurate enough to be useful, but not production-grade. Swap `analyzeWithCNN()` in `server/utils/diagnosisEngine.js` for a larger/better-trained model (a Python/FastAPI microservice, TensorFlow Serving endpoint, or a hosted vision API). Keep the same return shape (`{ diagnosis, confidence, affectedArea, treatment }`) and the rest of the app needs no changes.
- **Real weather:** set `WEATHER_API_KEY` in `server/.env` to a free [OpenWeatherMap](https://openweathermap.org/api) key — `weatherService.js` switches automatically.
- **Real market data:** already wired — set `MARKET_API_KEY` in `server/.env` to a free [data.gov.in](https://www.data.gov.in/user) key and `marketData.js` switches automatically.
- **Real LLM chatbot:** already wired — set `ANTHROPIC_API_KEY` or `OPENROUTER_API_KEY` in `server/.env` and `chatEngine.js` switches automatically.
- **Image storage:** uploads currently go to local disk (`server/uploads/`). For production, swap `middleware/upload.js`'s disk storage for an S3/Cloudinary storage engine — the rest of the app only depends on `req.file.filename`/URL.

---

## 8. Notes

- Passwords are hashed with bcrypt; JWTs expire per `JWT_EXPIRES_IN`.
- CORS is restricted to `CLIENT_URL`.
- `POST /api/scans` saves each scan to MongoDB, so it needs a reachable database; without one the upload is processed but the request times out after 10 s. The pure-logic endpoints (crop, soil, irrigation, yield) work without a database.
- `server/models/plant_disease_cnn/model.onnx` is about 72 MB, which makes clones large. Consider Git LFS if you add more models.
- Run `npm test` in `server/` (18 tests) and `npm run build` / `npm run lint` in `client/` before opening a PR.
- The server never crashes if MongoDB is unreachable at boot — it logs a warning and keeps serving non-DB routes; DB-backed routes will error until Mongo is reachable.
- Dark mode is the default theme; toggle in the navbar or Settings.

---

## 9. Credits

- Plant-disease CNN: a small MIT-licensed model trained on the PlantVillage dataset. <!-- TODO: add the model author/link and keep its licence text next to the model files in server/models/plant_disease_cnn/ -->
- Weather: [OpenWeatherMap](https://openweathermap.org/api). Market prices: [data.gov.in](https://www.data.gov.in/) Agmarknet.

## 10. License

[MIT](LICENSE)

---

## Agentic assistant (upgrade)

Set `LLM_PROVIDER` (`ollama`, `groq`, `gemini` or `openrouter`, all free or local; see `server/.env.example`) and the chatbot becomes a **tool-calling agent**. It decides which of AgriLens's own engines to run (weather, irrigation, soil, crop recommendation, yield, market prices, government schemes, your recent disease scans), reads the real results and answers from them. The chat UI shows which tools it checked.

- Tools run server-side with the farm and user taken from the authenticated request, never from model-supplied ids; arguments are validated and clamped.
- The loop is bounded, demo data is labelled as such, and any failure falls back to the rule-based assistant, so chat never breaks.
- Disease diagnosis stays with the image model; the agent only points to it.
