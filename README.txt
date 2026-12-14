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
  1. Image Processing     : magic-byte validation + safe storage (server.py save_image)
  2. Speech Recognition   : browser Web Speech API (app.js startVoice) - works in Chrome/Edge
  3. LLM Catalog Generation: Ollama API (server.py generate_catalog) with rule-based fallback
  4. Translation          : Ollama API (server.py translate_text) with fallback
  5. ML Price Prediction  : linear regression trained by gradient descent in pure
                            Python (server.py train_price_model) - click "Train Price
                            Model" on the dashboard after adding 5+ priced products
  Note: Ollama is OPTIONAL. Without it, catalog generation and translation use
  built-in smart fallbacks, so the whole project still works end-to-end.

OPTIONAL: ENABLE FULL LLM AI
  1. Install Ollama from ollama.ai (a separate app, not a pip package)
  2. Run:  ollama pull llama3.2
  3. Restart server.py - catalog generation and translation now use the LLM

VIVA / REPORT POINTS
  - One shared database (sap.db: users, products, orders) - both interfaces
  - Token auth (HMAC-signed, same principle as JWT) + salted SHA-256 passwords
  - Cart persists in browser localStorage (blueprint: persistence improvement)
  - Artisan approval required before publishing (human-in-the-loop)
  - Price model reports MAPE error after training (evaluation metric)
  - Payment gateway intentionally excluded (as per blueprint scope)

DEPLOY A PUBLIC DEMO
  GitHub Pages cannot run the Python backend. This repository includes a
  Render configuration for deploying the complete app:
  1. Open https://dashboard.render.com/blueprints/new
  2. Sign in to Render and connect the GitHub repository:
     https://github.com/santhoshcollege2-svg/smart-artisan-platform
  3. Select the repository and deploy the blueprint.
  4. Open the HTTPS URL Render provides.

  This free demo uses temporary storage. The database, accounts, products,
  uploaded images, and trained model may be lost when the service restarts or
  redeploys. The free service can also sleep when idle. Ollama is not hosted
  with this service, so catalog and translation requests use their fallbacks.
  Do not use real or sensitive data on the demo.