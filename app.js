/* Smart Artisan Platform - vanilla JS frontend (no packages, no build step) */
const $ = (id) => document.getElementById(id);
const API_BASE_URL = location.hostname === "github.io" || location.hostname.endsWith(".github.io")
  ? "https://smart-artisan-platform.onrender.com" : "";
const CATEGORIES = ["All","Home Decor","Textiles","Pottery","Jewellery","Woodwork","Painting","Clothing","Kitchenware","Toys","Other"];
const VOICE_LANGS = [["en-IN","English"],["hi-IN","Hindi"],["ta-IN","Tamil"],["te-IN","Telugu"],["bn-IN","Bengali"],["mr-IN","Marathi"],["kn-IN","Kannada"],["ml-IN","Malayalam"],["gu-IN","Gujarati"],["pa-IN","Punjabi"]];
const TRANSLATE_LANGS = [["en","English"],["hi","Hindi"],["ta","Tamil"],["te","Telugu"],
  ["bn","Bengali"],["mr","Marathi"],["kn","Kannada"],["ml","Malayalam"],["gu","Gujarati"],["pa","Punjabi"]];

let token = localStorage.getItem("sap_token") || "";
let user = JSON.parse(localStorage.getItem("sap_user") || "null");
let cart = JSON.parse(localStorage.getItem("sap_cart") || "[]");
let state = { view: "market", products: [], product: null, artisanProducts: [],
              orders: [], artisanOrders: [], q: "", category: "All", editingId: null, editProduct: null,
              processedImage: null, previewUrl: null };

/* ---------- helpers ---------- */
const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const imageUrl = (path) => `${API_BASE_URL}/${String(path || "").replace(/^\/+/, "")}`;
let toastTimer;
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.className = "toast show";
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = "toast", 2800);
}
async function api(path, opts = {}) {
  const headers = opts.headers || {};
  if (token) headers["Authorization"] = "Bearer " + token;
  let body = opts.body;
  if (body && !(body instanceof FormData)) { headers["Content-Type"] = "application/json"; body = JSON.stringify(body); }
  const method = opts.method || (body ? "POST" : "GET");
  const canRetry = method === "GET" || path === "/login";
  const retryDelays = [5000, 15000, 30000];
  let res;
  for (let attempt = 0; ; attempt++) {
    try {
      res = await fetch(API_BASE_URL + "/api" + path, { method, headers, body });
    } catch (e) {
      if (!canRetry || attempt >= retryDelays.length) {
        if (canRetry) throw new Error("Could not reach the server after retries. It may be waking up; wait a minute and try again.");
        throw e;
      }
    }
    if (res && (!canRetry || ![502, 503, 504].includes(res.status) || attempt >= retryDelays.length)) break;
    if (attempt === 0) toast("Server is waking up — retrying...");
    await new Promise(resolve => setTimeout(resolve, retryDelays[attempt]));
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (HTTP ${res.status})`);
  return data;
}
function setSession(t, u) {
  token = t; user = u;
  localStorage.setItem("sap_token", t); localStorage.setItem("sap_user", JSON.stringify(u));
}
function logout() {
  token = ""; user = null; cart = [];
  localStorage.removeItem("sap_token"); localStorage.removeItem("sap_user"); localStorage.setItem("sap_cart", "[]");
  go("market"); toast("Logged out");
}
function saveCart() { localStorage.setItem("sap_cart", JSON.stringify(cart)); }
function go(v) { state.view = v; render(); }
function money(n) { return "₹" + Number(n || 0).toLocaleString("en-IN"); }

/* ---------- navbar + router ---------- */
function renderNavbar() {
  const links = [`<a onclick="go('market')">Marketplace</a>`];
  if (user && user.role === "artisan") links.push(`<a onclick="go('artisan')">Dashboard</a>`);
  if (user && user.role === "customer") links.push(`<a onclick="go('orders')">My Orders</a>`);
  const count = cart.reduce((s, i) => s + i.quantity, 0);
  links.push(`<a onclick="go('cart')">🛒 Cart (${count})</a>`);
  links.push(user ? `<span>Hi, ${escapeHtml(user.name)} (${user.role})</span><a onclick="logout()">Logout</a>`
                  : `<a onclick="go('login')">Login</a>`);
  $("navbar").innerHTML = `<div class="brand" onclick="go('market')">🛕 Smart Artisan Platform</div>
                           <div class="nav-links">${links.join("")}</div>`;
}
function render() {
  renderNavbar();
  const views = { market: marketView, product: productView, login: loginView, register: registerView,
                  cart: cartView, orders: ordersView, artisan: dashboardView,
                  addproduct: addProductView, myproducts: myProductsView, artisanorders: artisanOrdersView };
  (views[state.view] || marketView)();
}

/* ---------- CUSTOMER: marketplace ---------- */
function marketView() {
  const catOptions = CATEGORIES.map(c =>
    `<option ${state.category === c ? "selected" : ""}>${c}</option>`).join("");
  $("root").innerHTML = `
    <div class="hero"><h1>Handmade with heritage 🪔</h1>
      <p>Discover authentic crafts directly from traditional artisans — catalogues, prices and translations powered by AI.</p></div>
    <div class="toolbar">
      <input id="search" placeholder="Search handmade products..." value="${escapeHtml(state.q)}"
             onkeydown="if(event.key==='Enter')doSearch()">
      <button class="btn btn-primary" onclick="doSearch()">Search</button>
      <select id="cat" style="width:170px" onchange="doSearch()">${catOptions}</select>
    </div>
    <p id="count" class="muted" style="margin-bottom:12px"></p>
    <div id="grid" class="grid"></div>`;
  loadProducts();
}
function doSearch() { state.q = $("search").value; state.category = $("cat").value; loadProducts(); }
async function loadProducts() {
  try {
    const p = new URLSearchParams();
    if (state.q && state.q !== "All") p.set("q", state.q);
    if (state.category && state.category !== "All") p.set("category", state.category);
    state.products = await api("/products?" + p.toString());
  } catch (e) { state.products = []; toast(e.message); }
  $("count").textContent = state.products.length + " handmade product(s) found";
  $("grid").innerHTML = state.products.map(productCard).join("") ||
    `<p class="muted">No products found. Try a different search.</p>`;
}
function productCard(p) {
  const tags = (p.tags || "").split(",").filter(t => t.trim())
    .map(t => `<span class="tag">${escapeHtml(t.trim())}</span>`).join("");
  return `<div class="card" onclick="openProduct(${p.id})">
    <img src="${escapeHtml(imageUrl(p.image_path))}" alt="${escapeHtml(p.title)}">
    <div class="card-body">
      <div class="card-title">${escapeHtml(p.title)}</div>
      <div class="muted">${escapeHtml(p.category)} · by ${escapeHtml(p.artisan_name || "Artisan")}</div>
      <div class="price">${money(p.price)}</div>
      <div class="tags">${tags}</div>
    </div></div>`;
}
async function openProduct(id) {
  try {
    state.product = await api("/products/" + id);
    state.view = "product"; render();
  } catch (e) { toast(e.message); }
}
function productView() {
  const p = state.product;
  if (!p) return go("market");
  $("root").innerHTML = `
    <div class="detail">
      <img src="${escapeHtml(imageUrl(p.image_path))}" alt="${escapeHtml(p.title)}">
      <div>
        <h2>${escapeHtml(p.title)}</h2>
        <p class="muted">${escapeHtml(p.category)} · by ${escapeHtml(p.artisan_name || "Artisan")}</p>
        <div class="tags" style="margin:10px 0">${(p.tags || "").split(",").filter(t => t.trim())
          .map(t => `<span class="tag">${escapeHtml(t.trim())}</span>`).join("")}</div>
        <p style="line-height:1.6">${escapeHtml(p.description)}</p>
        <div class="price" style="font-size:24px">${money(p.price)}</div>
        <div class="qty-row">
          <label><b>Qty:</b></label>
          <input id="qty" type="number" min="1" value="1">
        </div>
        <div class="actions">
          <button class="btn btn-primary" onclick="addToCartFromDetail()">🛒 Add to Cart</button>
          <button class="btn btn-green" onclick="buyNow()">⚡ Buy Now</button>
          <button class="btn btn-ghost" onclick="go('market')">← Back</button>
        </div>
      </div>
    </div>`;
}
function addToCart(p, qty) {
  const item = cart.find(i => i.product_id === p.id);
  if (item) item.quantity += qty;
  else cart.push({ product_id: p.id, title: p.title, price: p.price, image: p.image_path, quantity: qty });
  saveCart(); renderNavbar(); toast("Added to cart 🛒");
}
function addToCartFromDetail() {
  if (!user) { toast("Please login as a customer to order"); return go("login"); }
  if (user.role !== "customer") return toast("Switch to a customer account to order");
  addToCart(state.product, Math.max(1, parseInt($("qty").value) || 1));
}
function buyNow() { addToCartFromDetail(); if (user && user.role === "customer") go("cart"); }

/* ---------- CUSTOMER: cart + checkout ---------- */
function cartView() {
  if (!cart.length) {
    $("root").innerHTML = `<div class="page"><h2>Shopping Cart</h2>
      <p class="muted">Your cart is empty. <a onclick="go('market')" style="color:var(--primary)">Browse marketplace →</a></p></div>`;
    return;
  }
  const total = cart.reduce((s, i) => s + i.price * i.quantity, 0);
  $("root").innerHTML = `<div class="page"><h2>Shopping Cart</h2>` +
    cart.map((i, idx) => `
      <div class="row-item">
        <img src="${escapeHtml(imageUrl(i.image))}" alt="">
        <div class="grow"><b>${escapeHtml(i.title)}</b><div class="muted">${money(i.price)} each</div></div>
        <div class="row-actions">
          <button class="btn btn-small" onclick="changeQty(${idx},-1)">−</button>
          <b>${i.quantity}</b>
          <button class="btn btn-small" onclick="changeQty(${idx},1)">+</button>
          <button class="btn btn-small btn-danger" onclick="removeFromCart(${idx})">Remove</button>
        </div>
        <b>${money(i.price * i.quantity)}</b>
      </div>`).join("") + `
    <div class="row-item" style="font-size:18px"><div class="grow"><b>Total</b></div><b>${money(total)}</b></div>
    <div class="actions"><button class="btn btn-green" onclick="placeOrder()">✅ Place Order</button>
    <button class="btn btn-ghost" onclick="go('market')">Continue shopping</button></div></div>`;
}
function changeQty(idx, d) {
  cart[idx].quantity = Math.max(1, cart[idx].quantity + d);
  saveCart(); render();
}
function removeFromCart(idx) { cart.splice(idx, 1); saveCart(); render(); }
async function placeOrder() {
  if (!user) { toast("Please login as a customer first"); return go("login"); }
  if (user.role !== "customer") return toast("Login with a customer account to place orders");
  try {
    await api("/orders", { body: { items: cart.map(i => ({ product_id: i.product_id, quantity: i.quantity })) } });
    cart = []; saveCart();
    toast("🎉 Order placed successfully!");
    go("orders");
  } catch (e) { toast(e.message); }
}

/* ---------- CUSTOMER: my orders ---------- */
async function ordersView() {
  if (!user) { toast("Please login first"); return go("login"); }
  if (user.role !== "customer") return toast("This page is for customer accounts");
  $("root").innerHTML = `<div class="page"><h2>My Orders</h2><p class="muted">Loading...</p></div>`;
  try { state.orders = await api("/customer/orders"); } catch (e) { toast(e.message); state.orders = []; }
  $("root").innerHTML = `<div class="page"><h2>My Orders</h2>` +
    (state.orders.map(o => `
      <div class="row-item">
        <img src="${escapeHtml(imageUrl(o.product_image))}" alt="">
        <div class="grow"><b>${escapeHtml(o.product_title)}</b>
          <div class="muted">#${o.id} · ${escapeHtml(o.artisan_name || "")} · ${o.quantity} pc × ${money(o.unit_price)}</div>
          <div class="muted">Placed: ${o.created_at}</div></div>
        <span class="badge ${o.status}">${o.status}</span>
        <b>${money(o.total)}</b>
      </div>`).join("") || `<p class="muted">No orders yet. <a onclick="go('market')" style="color:var(--primary)">Start shopping →</a></p>`) +
    `</div>`;
}

/* ---------- AUTH ---------- */
function loginView() {
  $("root").innerHTML = `<div class="auth-box form-grid"><h2>Login</h2>
    <div class="field"><label>Email</label><input id="l-email" type="email" placeholder="you@example.com"></div>
    <div class="field"><label>Password</label><input id="l-pass" type="password" placeholder="••••••••"></div>
    <div class="actions"><button class="btn btn-primary" onclick="doLogin()">Login</button>
      <button class="btn btn-ghost" onclick="go('register')">Create account</button></div>
    <p class="muted" style="margin-top:12px">Demo: artisan@demo.com / demo1234 · customer@demo.com / demo1234</p></div>`;
}
async function doLogin() {
  try {
    const r = await api("/login", { body: { email: $("l-email").value.trim(), password: $("l-pass").value } });
    setSession(r.token, r.user);
    toast("Welcome back, " + r.user.name + "!");
    go(r.user.role === "artisan" ? "artisan" : "market");
  } catch (e) { toast(e.message); }
}
function registerView() {
  $("root").innerHTML = `<div class="auth-box form-grid"><h2>Create Account</h2>
    <div class="field"><label>Full name</label><input id="r-name" placeholder="Your name"></div>
    <div class="field"><label>Email</label><input id="r-email" type="email" placeholder="you@example.com"></div>
    <div class="field"><label>Password (min 6 chars)</label><input id="r-pass" type="password"></div>
    <div class="role-row">
      <label><input type="radio" name="role" value="artisan" checked> I am an Artisan (seller)</label>
      <label><input type="radio" name="role" value="customer"> I am a Customer (buyer)</label>
    </div>
    <div class="actions"><button class="btn btn-primary" onclick="doRegister()">Register</button>
      <button class="btn btn-ghost" onclick="go('login')">Back to login</button></div></div>`;
}
async function doRegister() {
  try {
    const role = document.querySelector('input[name="role"]:checked').value;
    const r = await api("/register", { body: { name: $("r-name").value.trim(),
      email: $("r-email").value.trim(), password: $("r-pass").value, role } });
    setSession(r.token, r.user);
    toast("Account created 🎉");
    go(r.user.role === "artisan" ? "artisan" : "market");
  } catch (e) { toast(e.message); }
}

/* ---------- ARTISAN: dashboard ---------- */
async function dashboardView() {
  if (!user) { toast("Please login first"); return go("login"); }
  if (user.role !== "artisan") return toast("This page is for artisan accounts");
  $("root").innerHTML = `<div class="page"><h2>Artisan Dashboard</h2><p class="muted">Loading...</p></div>`;
  try {
    state.artisanProducts = await api("/artisan/products");
    state.artisanOrders = await api("/artisan/orders");
  } catch (e) { return toast(e.message); }
  const published = state.artisanProducts.filter(p => p.status === "published").length;
  const revenue = state.artisanOrders.filter(o => o.status !== "cancelled").reduce((s, o) => s + o.total, 0);
  $("root").innerHTML = `
    <div class="page"><h2>🧑‍🎨 Artisan Dashboard</h2>
    <div class="stat-grid">
      <div class="stat"><b>${state.artisanProducts.length}</b>Total products</div>
      <div class="stat"><b>${published}</b>Published</div>
      <div class="stat"><b>${state.artisanOrders.length}</b>Orders</div>
      <div class="stat"><b>${money(revenue)}</b>Revenue</div>
    </div>
    <div class="menu">
      <button class="btn btn-primary" onclick="go('addproduct')">➕ Add New Product</button>
      <button class="btn" onclick="go('myproducts')">📦 My Products</button>
      <button class="btn" onclick="go('artisanorders')">🧾 Orders</button>
      <button class="btn" onclick="trainModel()">🤖 Train Price Model</button>
    </div>
    <p class="muted">Workflow: upload image → describe by voice/typing → AI generates catalogue → AI suggests price → you review → publish.</p></div>`;
}
async function trainModel() {
  try {
    const r = await api("/ai/train", { body: {} });
    toast(`Model trained on ${r.trained_on} products · MAPE ${r.mape_percent}%`);
  } catch (e) { toast(e.message); }
}

/* ---------- ARTISAN: add/edit product (with AI + voice) ---------- */
function addProductView() {
  const e = state.editProduct;
  const catOptions = CATEGORIES.slice(1).map(c =>
    `<option ${(e && e.category) === c ? "selected" : ""}>${c}</option>`).join("");
  const voiceOptions = VOICE_LANGS.map(([v, n]) => `<option value="${v}">${n}</option>`).join("");
  const trOptions = (selected) => TRANSLATE_LANGS.map(([code, name]) =>
    `<option value="${code}" ${code === selected ? "selected" : ""}>${name}</option>`).join("");
  $("root").innerHTML = `
  <div class="page"><h2>${state.editingId ? "✏️ Edit Product" : "➕ Add New Product"}</h2>
  <div class="form-grid">
    ${state.editingId
      ? `<div class="field"><label>Current image (cannot be changed while editing)</label>
           <img class="preview" style="display:block" src="${escapeHtml(imageUrl(e.image_path))}"></div>`
      : `<div class="field"><label>Product image (auto-resized to max 1600px; max 5 MB after processing)</label>
           <input type="file" id="p-image" accept="image/*" onchange="previewImage(this)">
           <img id="img-preview" class="preview"></div>`}
    <div class="field"><label>Step 1 — Describe your product (type or use the mic 🎙)</label>
      <div class="voice-row"><select id="voice-lang" style="flex:1">${voiceOptions}</select>
        <button class="btn" onclick="startVoice()">🎙 Speak</button></div>
      <textarea id="p-notes" rows="4" style="margin-top:8px"
        placeholder="e.g. Handmade wooden lamp made with traditional carving techniques, takes two days to complete">${escapeHtml(e ? e.description : "")}</textarea>
      <div class="actions"><button class="btn btn-primary" onclick="aiCatalog()">✨ Generate catalog with AI</button>
        <span id="ai-engine" class="muted" style="align-self:center"></span></div></div>
    <div class="field"><label>Step 2 — Review AI output: Title</label>
      <input id="p-title" value="${escapeHtml(e ? e.title : "")}" placeholder="Product title"></div>
    <div class="field"><label>Description</label>
      <textarea id="p-desc" rows="4">${escapeHtml(e ? e.description : "")}</textarea>
      <div class="tr-row"><label for="tr-source-lang">From</label>
        <select id="tr-source-lang" style="flex:1">${trOptions("en")}</select>
        <label for="tr-lang">To</label><select id="tr-lang" style="flex:1">${trOptions("hi")}</select>
        <button class="btn" onclick="translateDescription()">🌐 Translate</button></div>
      <small class="muted">Translation text and configured contact email are sent to MyMemory, an external service.</small>
      <div id="tr-out" class="tr-out" style="display:none"></div></div>
    <div class="field"><label>Category</label><select id="p-cat">${catOptions}</select></div>
    <div class="field"><label>Tags (comma separated)</label>
      <input id="p-tags" value="${escapeHtml(e ? e.tags : "")}" placeholder="Handmade, Traditional, ..."></div>
    <div class="field"><label>Step 3 — Price (₹)</label>
      <div class="price-row"><input id="p-price" type="number" min="0" step="10" value="${e && e.price ? e.price : ""}">
        <button class="btn" onclick="aiPrice()">🤖 AI suggest price</button></div></div>
    <div class="actions">
      <button class="btn btn-primary" onclick="saveProduct(false)">💾 Save draft</button>
      <button class="btn btn-green" onclick="saveProduct(true)">🚀 Save &amp; publish</button>
      <button class="btn btn-ghost" onclick="cancelEdit()">Cancel</button>
    </div></div></div>`;
}
function cancelEdit() { state.editingId = null; state.editProduct = null; go("myproducts"); }
async function processProductImage(file) {
  const bitmap = await createImageBitmap(file);
  try {
    if (bitmap.width * bitmap.height > 40000000) throw new Error("Image dimensions are too large");
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    if (!context) throw new Error("Image processing is unavailable in this browser");
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/webp", 0.82));
    if (!blob) throw new Error("Could not encode the processed image");
    if (blob.size > 5 * 1024 * 1024 && file.size <= 5 * 1024 * 1024) return file;
    if (blob.size > 5 * 1024 * 1024) throw new Error("Processed image is still larger than 5 MB");
    const extension = blob.type === "image/webp" ? ".webp" : blob.type === "image/jpeg" ? ".jpg" : ".png";
    const filename = file.name.replace(/\.[^.]+$/, "") + extension;
    return new File([blob], filename, { type: blob.type });
  } finally {
    bitmap.close();
  }
}
async function previewImage(input) {
  const f = input.files[0]; if (!f) return;
  const img = $("img-preview");
  if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
  state.processedImage = null;
  state.previewUrl = URL.createObjectURL(f);
  img.src = state.previewUrl; img.style.display = "block";
  try {
    state.processedImage = await processProductImage(f);
    if (state.processedImage !== f) {
      URL.revokeObjectURL(state.previewUrl);
      state.previewUrl = URL.createObjectURL(state.processedImage);
      img.src = state.previewUrl;
      toast("Image resized and optimized");
    }
  } catch (e) {
    toast("Image processing failed: " + e.message);
  }
}
function startVoice() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return toast("Voice input works in Chrome / Edge browsers only");
  const rec = new SR();
  rec.lang = $("voice-lang").value; rec.interimResults = false; rec.maxAlternatives = 1;
  rec.onresult = (ev) => {
    $("p-notes").value = ($("p-notes").value + " " + ev.results[0][0].transcript).trim();
    toast("✅ Voice captured");
  };
  rec.onerror = (ev) => {
    if (ev.error === "not-allowed" || ev.error === "service-not-allowed") {
      return toast("Microphone access is blocked. Allow it for this site in your browser settings.");
    }
    if (ev.error === "no-speech") return toast("No speech detected. Try speaking after listening starts.");
    if (ev.error === "audio-capture") return toast("No microphone was found.");
    toast("Voice error — check microphone permission and try again");
  };
  try { rec.start(); }
  catch (e) { toast("Could not start voice input. Check microphone permission and try again."); return; }
  toast("🎙 Listening... speak now");
}
async function aiCatalog() {
  const notes = $("p-notes").value.trim();
  if (!notes) return toast("Describe the product first (type or use the mic)");
  $("ai-engine").textContent = "Generating with AI...";
  try {
    const r = await api("/ai/catalog", { body: { notes } });
    $("p-title").value = r.title;
    $("p-desc").value = r.description;
    $("p-cat").value = CATEGORIES.includes(r.category) ? r.category : "Other";
    $("p-tags").value = (r.tags || []).join(", ");
    $("ai-engine").textContent = "AI engine: " + r.engine;
    toast("✨ Catalog generated — review and edit before saving");
  } catch (e) { $("ai-engine").textContent = ""; toast(e.message); }
}
async function translateDescription() {
  try {
    const r = await api("/ai/translate", { body: { text: $("p-desc").value,
      sourceLanguage: $("tr-source-lang").value, language: $("tr-lang").value } });
    const out = $("tr-out"); out.style.display = "block";
    out.innerHTML = `<b>Translation (${escapeHtml(r.engine)}):</b><br>${escapeHtml(r.translated)}
      <div style="margin-top:8px"><button class="btn btn-small" onclick="useTranslation()">Use as description</button></div>`;
  } catch (e) { toast(e.message); }
}
function useTranslation() { $("p-desc").value = state.translatedText || $("p-desc").value; }
async function aiPrice() {
  try {
    const r = await api("/ai/price", { body: { title: $("p-title").value, description: $("p-desc").value,
      category: $("p-cat").value, tags: $("p-tags").value } });
    $("p-price").value = r.price;
    toast(`💰 Suggested ${money(r.price)} (${r.method})`);
  } catch (e) { toast(e.message); }
}
async function saveProduct(publish) {
  const data = { title: $("p-title").value.trim(), description: $("p-desc").value.trim(),
    category: $("p-cat").value, tags: $("p-tags").value.trim(),
    price: parseFloat($("p-price").value) || null };
  if (!data.title) return toast("Title is required");
  try {
    if (state.editingId) {
      await api("/artisan/products/" + state.editingId, { method: "PUT", body: data });
      if (publish) await api("/artisan/products/" + state.editingId + "/publish", { body: {} });
    } else {
      const originalImage = $("p-image").files[0];
      if (!originalImage) return toast("Please choose a product image");
      const img = state.processedImage || await processProductImage(originalImage);
      const fd = new FormData();
      Object.entries(data).forEach(([k, v]) => fd.append(k, v === null ? "" : v));
      fd.append("image", img);
      const res = await api("/artisan/products", { body: fd });
      if (publish) await api("/artisan/products/" + res.id + "/publish", { body: {} });
    }
    toast(publish ? "🚀 Product published to marketplace!" : "💾 Draft saved");
    state.editingId = null; state.editProduct = null;
    go("myproducts");
  } catch (e) { toast(e.message); }
}

/* ---------- ARTISAN: my products ---------- */
async function myProductsView() {
  if (!user || user.role !== "artisan") return go("artisan");
  try { state.artisanProducts = await api("/artisan/products"); } catch (e) { return toast(e.message); }
  $("root").innerHTML = `<div class="page"><h2>📦 My Products</h2>
    <div class="menu"><button class="btn btn-primary" onclick="go('addproduct')">➕ Add New Product</button></div>` +
    (state.artisanProducts.map(p => `
      <div class="row-item">
        <img src="${escapeHtml(imageUrl(p.image_path))}" alt="">
        <div class="grow"><b>${escapeHtml(p.title)}</b>
          <div class="muted">${escapeHtml(p.category)} · ${p.price ? money(p.price) : "No price set"}</div></div>
        <span class="badge ${p.status}">${p.status}</span>
        <div class="row-actions">
          ${p.status !== "published" ? `<button class="btn btn-small btn-green" onclick="publishProduct(${p.id})">🚀 Publish</button>` : ""}
          <button class="btn btn-small" onclick="editProduct(${p.id})">✏️ Edit</button>
          <button class="btn btn-small btn-danger" onclick="deleteProduct(${p.id})">🗑 Delete</button>
        </div></div>`).join("") || `<p class="muted">No products yet — add your first handmade product!</p>`) +
    `</div>`;
}
async function publishProduct(id) {
  try { const r = await api(`/artisan/products/${id}/publish`, { body: {} }); toast(r.message); myProductsView(); }
  catch (e) { toast(e.message); }
}
async function deleteProduct(id) {
  if (!confirm("Delete this product?")) return;
  try { await api(`/artisan/products/${id}`, { method: "DELETE" }); toast("Deleted"); myProductsView(); }
  catch (e) { toast(e.message); }
}
function editProduct(id) {
  const p = state.artisanProducts.find(x => x.id === id);
  if (!p) return;
  state.editingId = id;
  state.editProduct = { ...p, tags: p.tags, description: p.description };
  go("addproduct");
}

/* ---------- ARTISAN: orders ---------- */
async function artisanOrdersView() {
  if (!user || user.role !== "artisan") return go("artisan");
  try { state.artisanOrders = await api("/artisan/orders"); } catch (e) { return toast(e.message); }
  $("root").innerHTML = `<div class="page"><h2>🧾 Customer Orders</h2>` +
    (state.artisanOrders.map(o => `
      <div class="row-item">
        <img src="${escapeHtml(imageUrl(o.product_image))}" alt="">
        <div class="grow"><b>${escapeHtml(o.product_title)}</b>
          <div class="muted">#${o.id} · Customer: ${escapeHtml(o.customer_name || "")} · ${o.quantity} pc</div>
          <div class="muted">${o.created_at}</div></div>
        <b>${money(o.total)}</b>
        <select style="width:130px" onchange="setOrderStatus(${o.id}, this.value)">
          ${["placed","shipped","delivered","cancelled"].map(s =>
            `<option ${o.status === s ? "selected" : ""}>${s}</option>`).join("")}
        </select>
        <span class="badge ${o.status}">${o.status}</span>
      </div>`).join("") || `<p class="muted">No orders yet.</p>`) + `</div>`;
}
async function setOrderStatus(id, status) {
  try { await api(`/artisan/orders/${id}/status`, { body: { status } }); toast("Order updated"); artisanOrdersView(); }
  catch (e) { toast(e.message); }
}

/* keep translation output handy for "use as description" */
let _origTranslate = translateDescription;
translateDescription = async function () {
  try {
    const r = await api("/ai/translate", { body: { text: $("p-desc").value,
      sourceLanguage: $("tr-source-lang").value, language: $("tr-lang").value } });
    state.translatedText = r.translated;
    const out = $("tr-out"); out.style.display = "block";
    out.innerHTML = `<b>Translation (${escapeHtml(r.engine)}):</b><br>${escapeHtml(r.translated)}
      <div style="margin-top:8px"><button class="btn btn-small" onclick="$('p-desc').value=state.translatedText">Use as description</button></div>`;
  } catch (e) { toast(e.message); }
};

render();  // boot the app