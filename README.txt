SMART ARTISAN PLATFORM (SAP) - ZERO-PACKAGE EDITION
====================================================

APPLICATION FILES (5)
  server.py    - Complete backend: HTTP server, database, auth, AI modules
  index.html   - Frontend page shell
  style.css    - All styling
  app.js       - Both interfaces (Artisan + Customer)
  README.txt   - This file
  render.yaml  - Free Render web-service configuration
  .gitignore   - Excludes local runtime data from Git
  (sap.db and uploads/ folder are created automatically on first run)

HOW TO RUN (single command)
  1. Put all 5 files in one folder
  2. Run:   python server.py        (Python 3.8+ only - nothing to install)
  3. Open:  http://localhost:8000   (use Chrome or Edge for voice input)
  The database, uploads, trained model, and a random signing secret are
  created locally and are excluded from Git. To keep the signing secret
  stable across machines, set SAP_SECRET to a private value of 32+ characters.

DEMO ACCOUNTS (created automatically)
  Artisan  (seller)  : artisan@demo.com   / demo1234
  Customer (buyer)   : customer@demo.com  / demo1234
  (5 sample published products come pre-loaded)

WORKFLOW (matches project blueprint)
  ARTISAN: register/login -> add product -> upload image -> describe by VOICE
  or typing -> AI generates title/description/category/tags -> AI suggests
  price -> optional translation -> artisan reviews/edits -> publish
  CUSTOMER: register/login -> browse/search marketplace -> product details
  -> cart -> place order -> track order status
  ARTISAN: manage orders (placed -> shipped -> delivered)

AI MODULES MAPPING (for your report)
  1. Image Processing     : browser resize/WEBP optimization + server magic-byte validation and safe storage
  2. Speech Recognition   : browser Web Speech API (app.js startVoice) - works in Chrome/Edge
  3. LLM Catalog Generation: Ollama API (server.py generate_catalog) with rule-based fallback
  4. Translation          : MyMemory external translation API (server.py translate_text)
  5. ML Price Prediction  : linear regression trained by gradient descent in pure
                            Python (server.py train_price_model) - click "Train Price
                            Model" on the dashboard after adding 5+ priced products
  Note: Ollama is OPTIONAL and is only used for catalog generation. Translation
  sends the description to the external MyMemory service. Its free anonymous
  anonymous quota is 5,000 characters per day. Set SAP_TRANSLATION_EMAIL to a
  valid contact email in Render's environment settings for the documented
  50,000-character daily quota. The contact email and translation text are sent
  to MyMemory. Longer descriptions are split into valid request segments, and
  provider or quota errors are shown to the artisan.

OPTIONAL: ENABLE FULL LLM AI
  1. Install Ollama from ollama.ai (a separate app, not a pip package)
  2. Run:  ollama pull llama3.2
  3. Restart server.py - catalog generation uses Ollama when it is available.
     Translation continues to use the external MyMemory service.

VIVA / REPORT POINTS
  - One shared database (sap.db: users, products, orders) - both interfaces
  - Token auth (HMAC-signed, same principle as JWT) + salted SHA-256 passwords
  - Cart persists in browser localStorage (blueprint: persistence improvement)
  - Artisan approval required before publishing (human-in-the-loop)
  - Price model reports MAPE error after training (evaluation metric)
  - Payment gateway intentionally excluded (as per blueprint scope)

DEPLOY A PUBLIC DEMO
  GitHub Pages hosts the frontend; the Python API runs on Render. When the
  app is opened from GitHub Pages, it automatically sends API and image
  requests to the Render service.
  GitHub Pages URL:
    https://santhoshcollege2-svg.github.io/smart-artisan-platform/
  Render API:
    https://smart-artisan-platform.onrender.com

  The backend is configured through render.yaml. Deploy it from the Render
  dashboard if it is not already running.

  This free demo uses temporary storage. The database, accounts, products,
  uploaded images, and trained model may be lost when the service restarts or
  redeploys. The free service can also sleep when idle. Ollama is not hosted
  with this service, so catalog generation uses its rule-based fallback.
  MyMemory translation requires internet access and is subject to its free
  quota. Set SAP_TRANSLATION_EMAIL in the Render dashboard to raise the quota.
  Do not use real or sensitive data on the demo.