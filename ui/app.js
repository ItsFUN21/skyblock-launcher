const $ = (id) => document.getElementById(id);

let currentConfig = {};
let launchOnlineMode = false;
let activeWorldFolder = "SkyblockIsland";
let activePlayerUid = null;
let cachedDeliveries = [];
let cachedQuests = [];
let cachedAchievements = [];
let cachedNetworkPlayers = [];
let cachedNetworkFriends = [];
let cachedIncomingRequests = [];
let prevPendingFriendReqsCount = null;
let cachedGifts = [];
let activeProfileUsername = "";
let activeProfileData = null;
let prevFriendsInWorld = new Set();
let hasLoadedFriendsOnce = false;
let prevPendingGiftsCount = null;
let loadedSkins = [];
let isDeliveryBusy = false;
let isQuestBusy = false;
let isAutoSyncBusy = false;
let isUpdatingApp = false;
let isProfileActionBusy = false;
let isGiftOpenBusy = false;
let radminNetworkInfo = { name: "", password: "" };
let appUpdateInfo = {
  localVersion: "",
  localChangelog: "",
  remoteVersion: "",
  remoteChangelog: "",
  updateAvailable: false,
  checked: false,
};
let pendingSellItem = null;
let crateAnimTimer = null;
let pendingCrateDrops = null;
let authMode = "login";

const RARITY_LABELS = {
  common: "Обычный",
  rare: "Редкий",
  epic: "Эпический",
  legendary: "Легендарный",
};
const RARITY_ORDER = { common: 0, rare: 1, epic: 2, legendary: 3 };
const QUEST_DIFF_LABELS = {
  easy: "Лёгкий",
  medium: "Средний",
  hard: "Сложный",
};
const PRESENCE_LABELS = {
  in_world: "В своём мире",
  in_friend_world: "В мире друга",
  online: "В лаунчере",
  offline: "Не в сети",
};

const ACHIEVEMENT_DESCRIPTIONS = {
  openInventory: "Проживи 1 сутки, получи опыт, поставь любой блок или возьми предмет в инвентарь.",
  mineWood: "Возьми в инвентарь бревно, доски или палки (либо поставь доски или верстак на острове).",
  buildWorkBench: "Скрафти верстак и держи его в инвентаре или поставь на острове.",
  buildPickaxe: "Скрафти любую кирку и держи её в инвентаре.",
  buildFurnace: "Скрафти печь и держи её в инвентаре или поставь на острове.",
  acquireIron: "Получи железный слиток, блок или любой железный предмет/броню в инвентарь (вёдра не считаются).",
  buildHoe: "Скрафти любую мотыгу и держи её в инвентаре.",
  makeBread: "Скрафти хлеб и держи его в инвентаре.",
  bakeCake: "Скрафти торт и держи его в инвентаре или поставь на острове.",
  buildBetterPickaxe: "Скрафти каменную, железную, золотую или алмазную кирку и держи её в инвентаре.",
  cookFish: "Пожарь рыбу и держи её в инвентаре.",
  onARail: "Поставь минимум 10 рельс на острове или держи вагонетку в инвентаре.",
  buildSword: "Скрафти любой меч и держи его в инвентаре.",
  killEnemy: "Получи в инвентарь дроп с враждебных мобов (гнилая плоть, кость, стрела, порох, нить, паучий глаз, жемчуг Края или стержень ифрита).",
  killCow: "Получи в инвентарь кожу или сырую/жареную говядину.",
  flyPig: "Получи седло и держи его в инвентаре.",
  snipeSkeleton: "Держи в инвентаре одновременно лук и стрелы.",
  diamonds: "Получи алмаз, алмазный блок, алмазный инструмент/броню, проигрыватель или стол зачарований.",
  portal: "Построй и зажги портал в Ад прямо на острове в Обычном мире.",
  ghast: "Получи слезу гаста и держи её в инвентаре.",
  blazeRod: "Получи огненный стержень или огненный порошок в инвентарь.",
  potion: "Скрафти зелье или варочную стойку (в инвентаре или поставь на острове).",
  theEnd: "Получи эндерняк или яйцо дракона (в инвентаре или поставь в Обычном мире).",
  theEnd2: "Получи яйцо дракона (в инвентаре или поставь в Обычном мире).",
  enchantments: "Скрафти стол зачарований и держи его в инвентаре или поставь на острове.",
  overkill: "Держи в инвентаре зачарованный меч или накопи 20+ уровень опыта.",
  bookcase: "Скрафти книжную полку и держи её в инвентаре или поставь на острове.",
};


const SUNFLOWER_FALLBACK =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" shape-rendering="crispEdges">
      <rect x="6" y="1" width="4" height="2" fill="#facc15"/>
      <rect x="3" y="3" width="10" height="10" fill="#eab308"/>
      <rect x="1" y="6" width="14" height="4" fill="#facc15"/>
      <rect x="6" y="13" width="4" height="2" fill="#facc15"/>
      <rect x="5" y="5" width="6" height="6" fill="#713f12"/>
      <rect x="6" y="6" width="4" height="4" fill="#451a03"/>
    </svg>`
  );

const ITEM_TEXTURES = {
  "1": "blocks/stone.png",
  "2": "blocks/grass_side.png",
  "3": "blocks/dirt.png",
  "4": "blocks/cobblestone.png",
  "5": "blocks/planks_oak.png",
  "5:1": "blocks/planks_spruce.png",
  "5:2": "blocks/planks_birch.png",
  "5:3": "blocks/planks_jungle.png",
  "6": "blocks/sapling_oak.png",
  "6:1": "blocks/sapling_spruce.png",
  "6:2": "blocks/sapling_birch.png",
  "6:3": "blocks/sapling_jungle.png",
  "7": "blocks/bedrock.png",
  "12": "blocks/sand.png",
  "13": "blocks/gravel.png",
  "14": "blocks/gold_ore.png",
  "15": "blocks/iron_ore.png",
  "16": "blocks/coal_ore.png",
  "17": "blocks/log_oak.png",
  "17:1": "blocks/log_spruce.png",
  "17:2": "blocks/log_birch.png",
  "17:3": "blocks/log_jungle.png",
  "18": "blocks/leaves_oak.png",
  "18:1": "blocks/leaves_spruce.png",
  "18:2": "blocks/leaves_birch.png",
  "18:3": "blocks/leaves_jungle.png",
  "19": "blocks/sponge.png",
  "20": "blocks/glass.png",
  "23": "blocks/dispenser_front_horizontal.png",
  "29": "blocks/piston_top_sticky.png",
  "35": "blocks/wool_colored_white.png",
  "45": "blocks/brick.png",
  "47": "blocks/bookshelf.png",
  "48": "blocks/cobblestone_mossy.png",
  "49": "blocks/obsidian.png",
  "50": "blocks/torch_on.png",
  "54": "blocks/planks_oak.png",
  "58": "blocks/crafting_table_front.png",
  "61": "blocks/furnace_front_off.png",
  "79": "blocks/ice.png",
  "80": "blocks/snow.png",
  "81": "blocks/cactus_side.png",
  "82": "blocks/clay.png",
  "86": "blocks/pumpkin_face_off.png",
  "87": "blocks/netherrack.png",
  "88": "blocks/soul_sand.png",
  "89": "blocks/glowstone.png",
  "98": "blocks/stonebrick.png",
  "98:1": "blocks/stonebrick_mossy.png",
  "98:2": "blocks/stonebrick_cracked.png",
  "98:3": "blocks/stonebrick_carved.png",
  "110": "blocks/mycelium_side.png",
  "112": "blocks/nether_brick.png",
  "120": "blocks/endframe_top.png",
  "121": "blocks/end_stone.png",
  "122": "blocks/dragon_egg.png",
  "131": "blocks/trip_wire_source.png",
  "138": "blocks/beacon.png",
  "155": "blocks/quartz_block_side.png",
  "170": "blocks/hay_block_side.png",
  "172": "blocks/hardened_clay.png",
  "173": "blocks/coal_block.png",
  "256": "items/iron_shovel.png",
  "257": "items/iron_pickaxe.png",
  "258": "items/iron_axe.png",
  "259": "items/flint_and_steel.png",
  "260": "items/apple.png",
  "261": "items/bow_standby.png",
  "262": "items/arrow.png",
  "263": "items/coal.png",
  "263:1": "items/charcoal.png",
  "264": "items/diamond.png",
  "265": "items/iron_ingot.png",
  "266": "items/gold_ingot.png",
  "267": "items/iron_sword.png",
  "276": "items/diamond_sword.png",
  "277": "items/diamond_shovel.png",
  "278": "items/diamond_pickaxe.png",
  "279": "items/diamond_axe.png",
  "280": "items/stick.png",
  "287": "items/string.png",
  "288": "items/feather.png",
  "289": "items/gunpowder.png",
  "295": "items/seeds_wheat.png",
  "296": "items/wheat.png",
  "297": "items/bread.png",
  "318": "items/flint.png",
  "320": "items/porkchop_cooked.png",
  "322": "items/apple_golden.png",
  "325": "items/bucket_empty.png",
  "326": "items/bucket_water.png",
  "327": "items/bucket_lava.png",
  "329": "items/saddle.png",
  "331": "items/redstone_dust.png",
  "332": "items/snowball.png",
  "334": "items/leather.png",
  "337": "items/clay_ball.png",
  "338": "items/reeds.png",
  "340": "items/book_normal.png",
  "341": "items/slimeball.png",
  "344": "items/egg.png",
  "348": "items/glowstone_dust.png",
  "351:3": "items/dye_powder_brown.png",
  "351:4": "items/dye_powder_blue.png",
  "352": "items/bone.png",
  "354": "items/cake.png",
  "358": "items/map_filled.png",
  "360": "items/melon.png",
  "361": "items/seeds_pumpkin.png",
  "362": "items/seeds_melon.png",
  "364": "items/beef_cooked.png",
  "366": "items/chicken_cooked.png",
  "367": "items/rotten_flesh.png",
  "368": "items/ender_pearl.png",
  "369": "items/blaze_rod.png",
  "370": "items/ghast_tear.png",
  "372": "items/nether_wart.png",
  "381": "items/ender_eye.png",
  "383": "items/spawn_egg.png",
  "384": "items/experience_bottle.png",
  "388": "items/emerald.png",
  "391": "items/carrot.png",
  "392": "items/potato.png",
  "394": "items/potato_poisonous.png",
  "397": "items/skull_skeleton.png",
  "397:0": "items/skull_skeleton.png",
  "397:1": "items/skull_wither.png",
  "397:2": "items/skull_zombie.png",
  "397:3": "items/skull_steve.png",
  "397:4": "items/skull_creeper.png",
  "399": "items/nether_star.png",
  "403": "items/book_enchanted.png",
  "406": "items/quartz.png",
  "420": "items/lead.png",
  "421": "items/name_tag.png",
  "2256": "items/record_13.png",
  "2257": "items/record_cat.png",
  "2258": "items/record_blocks.png",
  "2259": "items/record_chirp.png",
  "2260": "items/record_far.png",
  "2261": "items/record_mall.png",
  "2262": "items/record_mellohi.png",
  "2263": "items/record_stal.png",
  "2264": "items/record_strad.png",
  "2265": "items/record_ward.png",
  "2266": "items/record_11.png",
  "2267": "items/record_wait.png",
};

const FALLBACK_ICON_SVG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" shape-rendering="crispEdges">
      <rect x="2" y="2" width="12" height="12" fill="#3b4252"/>
      <rect x="3" y="3" width="10" height="4" fill="#6b7280"/>
      <rect x="3" y="7" width="10" height="6" fill="#4b5563"/>
    </svg>`
  );


function isEnchantedItem(itemId, damage, nbtJson) {
  if (
    Number(itemId) === 403 ||
    (Number(itemId) === 322 && Number(damage) === 1) ||
    Number(itemId) === 399
  ) {
    return true;
  }
  if (!nbtJson) return false;
  try {
    const tag = typeof nbtJson === "string" ? JSON.parse(nbtJson) : nbtJson;
    if (!tag || typeof tag !== "object") return false;
    return (
      (Array.isArray(tag.ench) && tag.ench.length > 0) ||
      (Array.isArray(tag.StoredEnchantments) && tag.StoredEnchantments.length > 0)
    );
  } catch {
    return false;
  }
}

const TEX_BASE = "./assets/textures/";
const TEX_CDN_BASE =
  "https://raw.githubusercontent.com/InventivetalentDev/minecraft-assets/1.12.2/assets/minecraft/textures/";

const SUNFLOWER_REL = "blocks/double_plant_sunflower_front.png";
const SUNFLOWER_URL = `${TEX_BASE}${SUNFLOWER_REL}`;

function handleTexError(img, rel, fallback) {
  if (!img.dataset.cdnTried && rel) {
    img.dataset.cdnTried = "1";
    img.src = `${TEX_CDN_BASE}${rel}`;
    return;
  }
  img.onerror = null;
  img.src = fallback;
}

async function callApi(method, ...args) {
  const api = window.pywebview?.api;
  if (!api || typeof api[method] !== "function") {
    return { ok: false, error: `Метод API недоступен: ${method}` };
  }
  const res = await api[method](...args);
  if (res && res.auth_required) {
    currentConfig.username = "";
    setAuthMode("login");
    showAuthOverlay(true);
  }
  return res;
}

function getItemTextureRel(itemId, damage = 0) {
  const key = `${itemId}:${damage}`;
  return ITEM_TEXTURES[key] || ITEM_TEXTURES[String(itemId)] || "";
}

function getItemIconUrl(itemId, damage = 0) {
  const rel = getItemTextureRel(itemId, damage);
  return rel ? `${TEX_BASE}${rel}` : FALLBACK_ICON_SVG;
}

function renderItemIconHtml(itemId, damage = 0, nbtJson = "") {
  const rel = getItemTextureRel(itemId, damage);
  const url = rel ? `${TEX_BASE}${rel}` : FALLBACK_ICON_SVG;
  const glint = isEnchantedItem(itemId, damage, nbtJson);
  return `
    <div class="item-icon-box${glint ? " enchanted" : ""}">
      <img class="item-icon-img" src="${url}" alt="" loading="lazy"
           onerror="handleTexError(this, '${rel}', '${FALLBACK_ICON_SVG}')" />
    </div>
  `;
}

function renderCoinIconHtml(small = true) {
  return `<img class="coin-icon${small ? " sm" : ""}" src="${SUNFLOWER_URL}" alt="" onerror="handleTexError(this, '${SUNFLOWER_REL}', '${SUNFLOWER_FALLBACK}')" />`;
}

function initCoinIcons() {
  document.querySelectorAll(".coin-icon").forEach((img) => {
    img.dataset.cdnTried = "";
    img.onerror = () => handleTexError(img, SUNFLOWER_REL, SUNFLOWER_FALLBACK);
    img.src = SUNFLOWER_URL;
  });
}

function formatEventTime(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    return d.toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

// --- Авторизация и регистрация ---
function setAuthMode(mode) {
  authMode = mode;
  document.querySelectorAll(".auth-tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.authMode === mode);
  });
  const confirmWrap = $("authConfirmWrap");
  const confirmInput = $("authPasswordConfirmInput");
  const submitBtn = $("authSubmitBtn");
  const errBox = $("authError");
  if (confirmWrap) confirmWrap.classList.toggle("hidden", mode !== "register");
  if (confirmInput) confirmInput.required = mode === "register";
  if (submitBtn) submitBtn.textContent = mode === "register" ? "Создать аккаунт" : "Войти";
  if (errBox) errBox.classList.add("hidden");
}

function showAuthOverlay(show) {
  const overlay = $("authOverlay");
  if (!overlay) return;
  overlay.classList.toggle("open", show);
  overlay.setAttribute("aria-hidden", show ? "false" : "true");
  if (show) {
    setTimeout(() => $("authUsernameInput")?.focus(), 100);
  }
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const username = ($("authUsernameInput")?.value || "").trim();
  const password = $("authPasswordInput")?.value || "";
  const confirm = $("authPasswordConfirmInput")?.value || "";
  const errBox = $("authError");
  const submitBtn = $("authSubmitBtn");

  if (errBox) errBox.classList.add("hidden");

  if (authMode === "register" && password !== confirm) {
    if (errBox) {
      errBox.textContent = "Пароли не совпадают";
      errBox.classList.remove("hidden");
    }
    return;
  }

  if (submitBtn) submitBtn.disabled = true;
  try {
    const res =
      authMode === "register"
        ? await window.pywebview.api.auth_register(username, password)
        : await window.pywebview.api.auth_login(username, password);

    if (!res.ok) {
      if (errBox) {
        errBox.textContent = res.error || "Ошибка авторизации";
        errBox.classList.remove("hidden");
      }
      return;
    }

    $("authPasswordInput").value = "";
    $("authPasswordConfirmInput").value = "";
    hasLoadedFriendsOnce = false;
    prevFriendsInWorld = new Set();
    prevPendingGiftsCount = null;
    showAuthOverlay(false);
    showToast(res.message);
    await loadConfig();
    await Promise.all([
      loadSkins(),
      loadMarket(),
      syncSkyblockInventory(),
      loadStats(),
      sendHeartbeatAndRefresh(),
      loadSocialTab(),
    ]);
    await loadQuests();
    await autoSyncWorldProgress(false);
  } finally {
    if (submitBtn) submitBtn.disabled = false;
  }
}

async function handleLogout() {
  const res = await window.pywebview.api.auth_logout();
  if (res.ok) {
    currentConfig.username = "";
    cachedDeliveries = [];
    cachedQuests = [];
    cachedAchievements = [];
    cachedNetworkPlayers = [];
    cachedNetworkFriends = [];
    cachedGifts = [];
    hasLoadedFriendsOnce = false;
    prevFriendsInWorld = new Set();
    prevPendingGiftsCount = null;
    const accEl = $("accountUsername");
    if (accEl) accEl.textContent = "—";
    updateBalanceDisplays("—");
    updateDeliveryBadge(0);
    updateGiftsBadge(0);
    updateQuestsBadge([]);
    renderFriends([]);
    setAuthMode("login");
    showAuthOverlay(true);
    showToast(res.message);
  }
}

// --- Менеджер скинов (пиксельный рендер .png на canvas) ---
function createSkinBodyCanvas(dataUrl, scale = 6) {
  const canvas = document.createElement("canvas");
  canvas.className = "skin-canvas";
  canvas.width = 16 * scale;
  canvas.height = 32 * scale;
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingEnabled = false;

  const img = new Image();
  img.onload = () => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = false;
    const is64 = img.height >= 64;

    const drawPart = (sx, sy, sw, sh, dx, dy) => {
      ctx.drawImage(img, sx, sy, sw, sh, dx * scale, dy * scale, sw * scale, sh * scale);
    };

    const drawMirrored = (sx, sy, sw, sh, dx, dy) => {
      ctx.save();
      ctx.translate((dx + sw) * scale, dy * scale);
      ctx.scale(-1, 1);
      ctx.drawImage(img, sx, sy, sw, sh, 0, 0, sw * scale, sh * scale);
      ctx.restore();
    };

    drawPart(8, 8, 8, 8, 4, 0);
    drawPart(40, 8, 8, 8, 4, 0);
    drawPart(20, 20, 8, 12, 4, 8);
    drawPart(44, 20, 4, 12, 0, 8);
    if (is64) drawPart(36, 52, 4, 12, 12, 8);
    else drawMirrored(44, 20, 4, 12, 12, 8);
    drawPart(4, 20, 4, 12, 4, 20);
    if (is64) drawPart(20, 52, 4, 12, 8, 20);
    else drawMirrored(4, 20, 4, 12, 8, 20);

    if (is64) {
      drawPart(20, 36, 8, 12, 4, 8);
      drawPart(44, 36, 4, 12, 0, 8);
      drawPart(52, 52, 4, 12, 12, 8);
      drawPart(4, 36, 4, 12, 4, 20);
      drawPart(4, 52, 4, 12, 8, 20);
    }
  };
  img.src = dataUrl;
  return canvas;
}

function renderMainSkinPreview() {
  const host = $("skinPreview");
  const nameLabel = $("selectedSkinName");
  if (!host) return;

  const selected = currentConfig.selected_skin || "";
  const found = loadedSkins.find((s) => s.filename === selected);

  if (found) {
    host.innerHTML = "";
    host.appendChild(createSkinBodyCanvas(found.data_url, 8));
    if (nameLabel) nameLabel.textContent = found.name;
  } else {
    if (nameLabel) nameLabel.textContent = "Стандартный";
    host.innerHTML = `
      <svg class="skin-svg" viewBox="0 0 16 32" shape-rendering="crispEdges">
        <rect x="4" y="1" width="8" height="8" fill="#c89673"/>
        <rect x="4" y="1" width="8" height="2" fill="#3b2718"/>
        <rect x="5" y="5" width="1" height="1" fill="#ffffff"/>
        <rect x="6" y="5" width="1" height="1" fill="#3b479e"/>
        <rect x="9" y="5" width="1" height="1" fill="#3b479e"/>
        <rect x="10" y="5" width="1" height="1" fill="#ffffff"/>
        <rect x="6" y="7" width="4" height="1" fill="#804e3b"/>
        <rect x="4" y="9" width="8" height="11" fill="#00a6a6"/>
        <rect x="1" y="9" width="3" height="5" fill="#008f8f"/>
        <rect x="1" y="14" width="3" height="6" fill="#c89673"/>
        <rect x="12" y="9" width="3" height="5" fill="#008f8f"/>
        <rect x="12" y="14" width="3" height="6" fill="#c89673"/>
        <rect x="4" y="20" width="4" height="9" fill="#3b3bb0"/>
        <rect x="8" y="20" width="4" height="9" fill="#3b3bb0"/>
        <rect x="4" y="29" width="4" height="2" fill="#4b4b4b"/>
        <rect x="8" y="29" width="4" height="2" fill="#4b4b4b"/>
      </svg>
    `;
  }
}

function renderSkinsModalGrid() {
  const grid = $("skinsGrid");
  if (!grid) return;
  grid.innerHTML = "";

  if (!loadedSkins.length) {
    grid.innerHTML = `<div class="hint">Скинов пока нет. Нажми «Загрузить скин», чтобы выбрать .png файл.</div>`;
    return;
  }

  const selected = currentConfig.selected_skin || "";
  loadedSkins.forEach((skin) => {
    const isEquipped = skin.filename === selected;
    const card = document.createElement("div");
    card.className = `skin-card${isEquipped ? " equipped" : ""}`;

    const preview = document.createElement("div");
    preview.className = "skin-card-preview";
    preview.appendChild(createSkinBodyCanvas(skin.data_url, 6));

    const nameEl = document.createElement("div");
    nameEl.className = "skin-card-name";
    nameEl.textContent = skin.name;

    const actions = document.createElement("div");
    actions.className = "skin-card-actions";
    actions.innerHTML = `
      <button class="btn ${isEquipped ? "secondary" : "primary"}" data-equip="1" type="button" ${isEquipped ? "disabled" : ""}>
        ${isEquipped ? "Надет" : "Надеть"}
      </button>
      <button class="btn danger" data-del="1" type="button">Удалить</button>
    `;

    actions.querySelector('[data-equip="1"]').onclick = async () => {
      const res = await callApi("equip_skin", skin.filename);
      if (res.ok) {
        currentConfig.selected_skin = res.selected_skin;
        renderMainSkinPreview();
        renderSkinsModalGrid();
        showToast(res.message);
      } else {
        showToast(res.error, true);
      }
    };

    actions.querySelector('[data-del="1"]').onclick = async () => {
      const res = await callApi("delete_skin", skin.filename);
      if (res.ok) {
        loadedSkins = res.skins || [];
        currentConfig.selected_skin = res.selected_skin || "";
        renderMainSkinPreview();
        renderSkinsModalGrid();
        showToast(res.message);
      } else {
        showToast(res.error, true);
      }
    };

    card.appendChild(preview);
    card.appendChild(nameEl);
    card.appendChild(actions);
    grid.appendChild(card);
  });
}

async function loadSkins() {
  const res = await callApi("list_skins");
  if (res && res.ok) {
    loadedSkins = res.skins || [];
    if (res.selected_skin !== undefined) {
      currentConfig.selected_skin = res.selected_skin;
    }
    renderMainSkinPreview();
    renderSkinsModalGrid();
  }
}

async function handleUploadSkin() {
  const btn = $("uploadSkinBtn");
  if (btn) btn.disabled = true;
  try {
    const res = await callApi("upload_skin");
    if (res && res.ok) {
      loadedSkins = res.skins || [];
      renderSkinsModalGrid();
      showToast(res.message);
    } else if (res?.error && res.error !== "Выбор отменён") {
      showToast(res.error, true);
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}

function openSkinModal() {
  loadSkins();
  const modal = $("skinModal");
  if (!modal) return;
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
}

function closeSkinModal() {
  const modal = $("skinModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

// --- Пиксельные SVG-модельки сундуков ---
function getChestSvg(type) {
  if (type === "ender") {
    return `
      <svg class="mc-chest-svg" viewBox="0 0 32 32" shape-rendering="crispEdges">
        <g class="chest-base">
          <rect x="4" y="14" width="24" height="14" fill="#0b1416"/>
          <rect x="5" y="15" width="22" height="12" fill="#132a2e"/>
          <rect x="6" y="16" width="20" height="10" fill="#1b3d42"/>
          <rect x="6" y="18" width="20" height="2" fill="#143035"/>
          <rect x="6" y="22" width="20" height="2" fill="#143035"/>
          <rect x="8" y="17" width="2" height="2" fill="#2c696f"/>
          <rect x="21" y="21" width="2" height="2" fill="#2c696f"/>
          <rect x="13" y="15" width="6" height="4" fill="#0b1416"/>
          <rect x="14" y="15" width="4" height="3" fill="#2e1a47"/>
        </g>
        <g class="chest-lid">
          <rect x="4" y="6" width="24" height="9" fill="#0b1416"/>
          <rect x="5" y="7" width="22" height="7" fill="#18363b"/>
          <rect x="6" y="8" width="20" height="5" fill="#224c52"/>
          <rect x="6" y="8" width="20" height="1" fill="#326c73"/>
          <rect x="13" y="11" width="6" height="5" fill="#0b1416"/>
          <rect x="14" y="12" width="4" height="3" fill="#a855f7"/>
          <rect x="15" y="13" width="2" height="1" fill="#e9d5ff"/>
        </g>
      </svg>
    `;
  }
  return `
    <svg class="mc-chest-svg" viewBox="0 0 32 32" shape-rendering="crispEdges">
      <g class="chest-base">
        <rect x="4" y="14" width="24" height="14" fill="#3b230d"/>
        <rect x="5" y="15" width="22" height="12" fill="#8f5b22"/>
        <rect x="6" y="16" width="20" height="10" fill="#a86e2b"/>
        <rect x="6" y="19" width="20" height="1" fill="#7c4d1b"/>
        <rect x="6" y="23" width="20" height="1" fill="#7c4d1b"/>
        <rect x="5" y="15" width="2" height="12" fill="#5e3a16"/>
        <rect x="25" y="15" width="2" height="12" fill="#5e3a16"/>
        <rect x="13" y="15" width="6" height="4" fill="#3b230d"/>
        <rect x="14" y="15" width="4" height="3" fill="#b4b8bf"/>
      </g>
      <g class="chest-lid">
        <rect x="4" y="6" width="24" height="9" fill="#3b230d"/>
        <rect x="5" y="7" width="22" height="7" fill="#a86e2b"/>
        <rect x="6" y="8" width="20" height="5" fill="#bf8034"/>
        <rect x="6" y="8" width="20" height="1" fill="#d89b4b"/>
        <rect x="5" y="7" width="2" height="7" fill="#5e3a16"/>
        <rect x="25" y="7" width="2" height="7" fill="#5e3a16"/>
        <rect x="13" y="11" width="6" height="5" fill="#3b230d"/>
        <rect x="14" y="12" width="4" height="3" fill="#e2e8f0"/>
        <rect x="15" y="13" width="2" height="1" fill="#94a3b8"/>
      </g>
    </svg>
  `;
}

// --- Тосты ---
let toastTimer = null;
function showToast(message, isError = false) {
  let toast = $("toast");
  if (!toast) {
    toast = document.createElement("div");
    toast.id = "toast";
    toast.style.cssText =
      "position:fixed;right:20px;bottom:20px;padding:12px 16px;border-radius:10px;" +
      "font-size:14px;color:#fff;z-index:3500;transition:opacity 0.2s ease,transform 0.2s ease;" +
      "opacity:0;transform:translateY(8px);pointer-events:none;";
    document.body.appendChild(toast);
  }
  toast.textContent = message;
  toast.style.background = isError ? "#c0392b" : "#1f7a4c";
  toast.style.opacity = "1";
  toast.style.transform = "translateY(0)";

  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateY(8px)";
  }, 3200);
}

// --- Вкладки ---
function setupTabs() {
  const buttons = document.querySelectorAll(".nav-btn[data-tab]");
  const tabs = document.querySelectorAll(".tab");

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      buttons.forEach((b) => b.classList.toggle("active", b === btn));
      tabs.forEach((t) => t.classList.toggle("active", t.id === `tab-${target}`));

      if (target === "market") {
        loadMarket();
        syncSkyblockInventory();
      } else if (target === "game") {
        loadMarket();
        loadQuests();
        loadNetworkPlayers(false);
        loadSocialTab();
        autoSyncWorldProgress(false);
      }
    });
  });
}

// --- Конфиг, профиль и запуск ---
function applyConfigToUI(res) {
  const cfg = res?.config ? { ...res.config, ...res } : res || {};
  currentConfig = cfg;
  activeWorldFolder = cfg.skyblock_world || "SkyblockIsland";

  if (cfg.radmin_network) {
    radminNetworkInfo = cfg.radmin_network;
    updateRadminNetworkBanner();
  }

  const gameDir = (cfg.game_dir || "").trim();
  const dirText = $("gameDirText");
  if (dirText) dirText.textContent = gameDir || "Папка игры не выбрана";

  const statusPill = $("statusPill");
  if (statusPill) {
    if (!gameDir) {
      statusPill.textContent = "Папка игры не выбрана";
      statusPill.classList.remove("ok");
    } else if (cfg.valid === false || cfg.exe_found === false) {
      statusPill.textContent = "Не найден Minecraft.Client.exe";
      statusPill.classList.remove("ok");
    } else {
      statusPill.textContent = "Игра готова к запуску";
      statusPill.classList.add("ok");
    }
  }

  const accEl = $("accountUsername");
  if (accEl) accEl.textContent = cfg.username || "—";

  setWorldMode(Boolean(cfg.online_mode), false);
  renderMainSkinPreview();
}

function updateRadminNetworkBanner() {
  const nameEl = $("radminNetName");
  const passEl = $("radminNetPass");
  const modalNet = $("networkPlayersNetName");
  if (nameEl && radminNetworkInfo?.name) nameEl.textContent = radminNetworkInfo.name;
  if (passEl && radminNetworkInfo?.password) passEl.textContent = radminNetworkInfo.password;
  if (modalNet && radminNetworkInfo?.name) modalNet.textContent = radminNetworkInfo.name;
}

function applyCratesConfig(crates, chances) {
  if (crates?.common) {
    if ($("commonCratePrice")) $("commonCratePrice").textContent = String(crates.common.price);
    if ($("giftOptCommon")) {
      $("giftOptCommon").textContent = `${crates.common.title} (${crates.common.price} монет)`;
    }
  }
  if (crates?.ender) {
    if ($("enderCratePrice")) $("enderCratePrice").textContent = String(crates.ender.price);
    if ($("giftOptEnder")) {
      $("giftOptEnder").textContent = `${crates.ender.title} (${crates.ender.price} монет)`;
    }
  }
  if (chances?.common) {
    const leg = Math.round((chances.common.legendary || 0) * 100);
    const epic = Math.round((chances.common.epic || 0) * 100);
    const norm = Math.max(0, 100 - leg - epic);
    if ($("commonChanceNormal")) $("commonChanceNormal").textContent = `${norm}%`;
    if ($("commonChanceEpic")) $("commonChanceEpic").textContent = `${epic}%`;
    if ($("commonChanceLeg")) $("commonChanceLeg").textContent = `${leg}%`;
  }
  if (chances?.ender) {
    const leg = Math.round((chances.ender.legendary || 0) * 100);
    const norm = Math.max(0, 100 - leg);
    if ($("enderChanceNormal")) $("enderChanceNormal").textContent = `${norm}%`;
    if ($("enderChanceLeg")) $("enderChanceLeg").textContent = `${leg}%`;
  }
}

async function copyText(text, label) {
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    showToast(`${label} скопировано`);
  } catch {
    showToast(`Не удалось скопировать`, true);
  }
}

async function loadConfig() {
  const res = await callApi("get_config");
  if (res && res.ok) {
    applyConfigToUI(res);
  } else if (res?.error) {
    showToast(res.error, true);
  }
}

async function handleChooseGameDir() {
  const res = await callApi("choose_game_dir");
  if (res && res.ok) {
    applyConfigToUI(res);
    showToast(`Папка выбрана: ${res.game_dir}`);
    await syncSkyblockInventory();
    loadQuests();
    autoSyncWorldProgress(false);
  } else if (res?.error && res.error !== "Выбор отменён") {
    showToast(res.error, true);
  }
}

function setWorldMode(isOnline, persist = false) {
  launchOnlineMode = Boolean(isOnline);
  document.querySelectorAll("#worldModeToggle .mode-btn").forEach((btn) => {
    btn.classList.toggle("active", (btn.dataset.mode === "online") === launchOnlineMode);
  });
  const playBtn = $("launchBtn");
  if (playBtn) {
    playBtn.textContent = launchOnlineMode ? "Играть (Онлайн)" : "Играть (Оффлайн)";
  }
  if (persist && typeof window.pywebview?.api?.save_config === "function") {
    window.pywebview.api.save_config({ online_mode: launchOnlineMode }).catch(() => {});
  }
}

async function handleLaunchGame() {
  const res = await callApi("launch_game", launchOnlineMode);
  if (res && res.ok) {
    showToast(res.message || "Игра запускается...");
    setTimeout(() => {
      sendHeartbeatAndRefresh();
      loadSocialTab();
    }, 3500);
  } else {
    showToast(res?.error || "Не удалось запустить игру", true);
  }
}

// --- Друзья, присутствие и игроки сети ---
async function joinNetworkFriend(player) {
  if (!player?.can_join || !player?.radmin_ip) {
    showToast("Друг сейчас не в своём мире", true);
    return;
  }
  const port = Number(player.host_port || 25565);
  const target = port !== 25565 ? `${player.radmin_ip}:${port}` : player.radmin_ip;
  const res = await callApi("join_friend", target, player.username);
  if (res && res.ok) {
    showToast(res.message);
    setTimeout(() => {
      sendHeartbeatAndRefresh();
      loadSocialTab();
    }, 3500);
  } else {
    showToast(res?.error || "Не удалось подключиться", true);
  }
}

function renderFriendRequests(requests) {
  const box = $("friendRequestsBox");
  if (!box) return;
  box.innerHTML = "";
  if (!requests || !requests.length) {
    box.classList.add("hidden");
    return;
  }
  box.classList.remove("hidden");
  const title = document.createElement("div");
  title.className = "friend-req-title";
  title.textContent = "Входящие заявки в друзья:";
  box.appendChild(title);
  requests.forEach((req) => {
    const row = document.createElement("div");
    row.className = "friend-req-row";
    row.innerHTML = `
      <strong>${escapeHtml(req.sender)}</strong>
      <div class="actions">
        <button class="btn primary btn-sm" data-acc="1" type="button">Принять</button>
        <button class="btn danger btn-sm" data-dec="1" type="button">Отклонить</button>
      </div>
    `;
    row.querySelector('[data-acc="1"]').onclick = async (e) => {
      e.target.disabled = true;
      const res = await callApi("respond_friend_request", req.sender, "accept");
      if (res && res.ok) {
        showToast(res.message);
        await loadNetworkPlayers(false);
      } else {
        showToast(res?.error || "Ошибка", true);
      }
    };
    row.querySelector('[data-dec="1"]').onclick = async (e) => {
      e.target.disabled = true;
      const res = await callApi("respond_friend_request", req.sender, "decline");
      if (res && res.ok) {
        showToast(res.message);
        await loadNetworkPlayers(false);
      } else {
        showToast(res?.error || "Ошибка", true);
      }
    };
    box.appendChild(row);
  });
}

function renderFriends(friends) {
  const list = $("friendsList");
  if (!list) return;
  list.innerHTML = "";

  if (!friends || !friends.length) {
    list.innerHTML = `<div class="hint">Список друзей пуст. Нажми «+ Игроки сети», чтобы добавить друзей.</div>`;
    return;
  }

  friends.forEach((f) => {
    const status = f.status || "offline";
    const statusLabel = PRESENCE_LABELS[status] || "Не в сети";
    const canJoin = Boolean(f.can_join && f.radmin_ip);
    const row = document.createElement("div");
    row.className = "list-item";
    row.innerHTML = `
      <div>
        <div class="friend-name-row">
          <span class="status-dot ${escapeHtml(status)}"></span>
          <strong>${escapeHtml(f.username)}</strong>
        </div>
        <div class="friend-status-text ${escapeHtml(status)}">${escapeHtml(statusLabel)}</div>
      </div>
      <div class="actions">
        <button class="btn ${canJoin ? "primary" : "secondary"} btn-sm" data-join="1" type="button"
          ${canJoin ? "" : "disabled"}
          title="${canJoin ? "Подключиться к миру друга" : "Подключение доступно только когда друг в своём мире"}">
          Подключиться
        </button>
        <button class="btn secondary btn-sm" data-profile="1" type="button">Профиль</button>
        <button class="btn danger btn-sm" data-remove="1" type="button" title="Удалить из друзей">×</button>
      </div>
    `;

    row.querySelector('[data-join="1"]').onclick = () => joinNetworkFriend(f);
    row.querySelector('[data-profile="1"]').onclick = () => openProfileModal(f.username);
    row.querySelector('[data-remove="1"]').onclick = async () => {
      const res = await callApi("remove_network_friend", f.username);
      if (res && res.ok) {
        showToast(res.message);
        await loadNetworkPlayers(false);
      } else {
        showToast(res?.error || "Не удалось удалить из друзей", true);
      }
    };
    list.appendChild(row);
  });
}

function renderNetworkPlayersModal() {
  const list = $("networkPlayersList");
  if (!list) return;
  const q = ($("networkPlayersSearch")?.value || "").trim().toLowerCase();
  list.innerHTML = "";

  const filtered = cachedNetworkPlayers.filter((p) =>
    !q || p.username.toLowerCase().includes(q)
  );

  if (!filtered.length) {
    list.innerHTML = `<div class="hint">Игроки не найдены.</div>`;
    return;
  }

  filtered.forEach((p) => {
    const status = p.status || "offline";
    const statusLabel = PRESENCE_LABELS[status] || "Не в сети";
    const row = document.createElement("div");
    row.className = "list-item";
    row.innerHTML = `
      <div>
        <div class="friend-name-row">
          <span class="status-dot ${escapeHtml(status)}"></span>
          <strong>${escapeHtml(p.username)}</strong>
        </div>
        <div class="friend-status-text ${escapeHtml(status)}">
          ${escapeHtml(statusLabel)} · ${p.days || 0} сут. · ${p.achievements_count || 0} дост.
        </div>
      </div>
      <div class="actions">
        <button class="btn secondary btn-sm" data-profile="1" type="button">Профиль</button>
        <button class="btn ${p.friendship_status === "none" || p.friendship_status === "incoming" ? "primary" : "secondary"} btn-sm" data-friend-btn="1" type="button" ${p.friendship_status === "outgoing" ? "disabled" : ""}>
          ${p.friendship_status === "friend" ? "В друзьях" : p.friendship_status === "outgoing" ? "Заявка отправлена" : p.friendship_status === "incoming" ? "Принять" : "+ Добавить"}
        </button>
      </div>
    `;

    row.querySelector('[data-profile="1"]').onclick = () => openProfileModal(p.username);
    const fBtn = row.querySelector('[data-friend-btn="1"]');
    fBtn.onclick = async () => {
      fBtn.disabled = true;
      try {
        const res = p.friendship_status === "friend"
          ? await callApi("remove_network_friend", p.username)
          : p.friendship_status === "incoming"
            ? await callApi("respond_friend_request", p.username, "accept")
            : await callApi("add_network_friend", p.username);
        if (res && res.ok) {
          showToast(res.message);
          await loadNetworkPlayers(false);
        } else {
          showToast(res?.error || "Ошибка", true);
        }
      } finally {
        fBtn.disabled = false;
      }
    };
    list.appendChild(row);
  });
}

async function loadNetworkPlayers(showErrors = false) {
  if (!currentConfig.username || $("authOverlay")?.classList.contains("open")) return;
  try {
    const res = await callApi("get_network_players");
    if (!res || !res.ok) {
      if (showErrors && res?.error && !res.auth_required) showToast(res.error, true);
      return;
    }

    if (res.network) {
      radminNetworkInfo = res.network;
      updateRadminNetworkBanner();
    }

    cachedNetworkPlayers = res.players || [];
    cachedNetworkFriends = res.friends || [];
    cachedIncomingRequests = res.incoming_requests || [];
    renderFriendRequests(cachedIncomingRequests);

    const nowInWorld = new Set(
      cachedNetworkFriends.filter((f) => f.can_join).map((f) => f.username)
    );
    if (hasLoadedFriendsOnce) {
      for (const name of nowInWorld) {
        if (!prevFriendsInWorld.has(name)) {
          showToast(`Друг ${name} открыл свой мир — можно подключиться!`);
        }
      }
    }
    prevFriendsInWorld = nowInWorld;
    hasLoadedFriendsOnce = true;

    renderFriends(cachedNetworkFriends);
    if ($("networkPlayersModal")?.classList.contains("open")) {
      renderNetworkPlayersModal();
    }
  } catch {
    // игнорируем временные сетевые сбои
  }
}

function openNetworkPlayersModal() {
  const modal = $("networkPlayersModal");
  if (!modal) return;
  if ($("networkPlayersSearch")) $("networkPlayersSearch").value = "";
  renderNetworkPlayersModal();
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  loadNetworkPlayers(true);
}

function closeNetworkPlayersModal() {
  const modal = $("networkPlayersModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function sendHeartbeatAndRefresh() {
  if (!currentConfig.username || $("authOverlay")?.classList.contains("open")) return;
  try {
    const hb = await callApi("send_heartbeat");
    if (hb && hb.ok) {
      if (hb.radmin) applyRadminStatusToPill(hb.radmin);
      const giftsCnt = Number(hb.pending_gifts_count || 0);
      updateGiftsBadge(giftsCnt);
      if (prevPendingGiftsCount !== null && giftsCnt > prevPendingGiftsCount) {
        showToast("Тебе пришёл подарочный сундук! Открой раздел «Подарки».");
      }
      prevPendingGiftsCount = giftsCnt;
      const reqCnt = Number(hb.pending_friend_requests_count || 0);
      if (prevPendingFriendReqsCount !== null && reqCnt > prevPendingFriendReqsCount) {
        showToast("Тебе пришла новая заявка в друзья!");
      }
      prevPendingFriendReqsCount = reqCnt;
    }
  } catch {
    // игнорируем временные сетевые сбои
  }
  await loadNetworkPlayers(false);
}

// --- Модалка профиля игрока ---
function renderProfileModal(profile) {
  if (!profile) return;
  activeProfileData = profile;
  activeProfileUsername = profile.username;

  $("profileUsername").textContent = profile.username;
  $("profileBalance").textContent = String(profile.balance ?? 0);

  const status = profile.presence?.status || "offline";
  const pill = $("profileStatusPill");
  if (pill) {
    pill.textContent = PRESENCE_LABELS[status] || "Не в сети";
    pill.className = `presence-pill ${status}`;
  }

  const st = profile.stats || {};
  $("profileStatDays").textContent = String(st.days ?? 0);
  $("profileStatXp").textContent = String(st.xp ?? 0);
  $("profileStatBlocks").textContent = String(st.blocks ?? 0);
  $("profileStatAchievements").textContent = `${st.claimed_achievements_count ?? 0} / ${st.total_achievements_count ?? 0}`;
  $("profileStatQuests").textContent = String(st.quests_completed ?? 0);
  $("profileStatEarned").textContent = String(st.total_earned ?? 0);

  const joinBtn = $("profileJoinBtn");
  const friendBtn = $("profileFriendToggleBtn");
  const interactions = $("profileInteractions");

  if (profile.is_self) {
    joinBtn?.classList.add("hidden");
    friendBtn?.classList.add("hidden");
    interactions?.classList.add("hidden");
  } else {
    interactions?.classList.remove("hidden");
    if (joinBtn) {
      const canJoin = Boolean(profile.is_friend && profile.presence?.can_join && profile.presence?.radmin_ip);
      joinBtn.classList.toggle("hidden", !canJoin);
      joinBtn.onclick = () =>
        joinNetworkFriend({
          username: profile.username,
          radmin_ip: profile.presence.radmin_ip,
          host_port: profile.presence.host_port,
          can_join: true,
        });
    }
    if (friendBtn) {
      const fs = profile.friendship_status || (profile.is_friend ? "friend" : "none");
      friendBtn.classList.remove("hidden");
      friendBtn.disabled = fs === "outgoing";
      friendBtn.textContent =
        fs === "friend" ? "Удалить из друзей"
        : fs === "outgoing" ? "Заявка отправлена"
        : fs === "incoming" ? "Принять заявку"
        : "+ В друзья";
      friendBtn.onclick = async () => {
        friendBtn.disabled = true;
        try {
          const res = fs === "friend"
            ? await callApi("remove_network_friend", profile.username)
            : fs === "incoming"
              ? await callApi("respond_friend_request", profile.username, "accept")
              : await callApi("add_network_friend", profile.username);
          if (res && res.ok) {
            showToast(res.message);
            await Promise.all([loadNetworkPlayers(false), openProfileModal(profile.username)]);
          } else {
            showToast(res?.error || "Ошибка", true);
          }
        } finally {
          friendBtn.disabled = false;
        }
      };
    }
  }
}

async function openProfileModal(username) {
  const modal = $("profileModal");
  if (!modal) return;
  activeProfileUsername = username;
  $("profileUsername").textContent = username || "Загрузка...";
  $("transferAmountInput").value = "";
  $("giftMessageInput").value = "";
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");

  const res = await callApi("get_player_profile", username);
  if (!res || !res.ok) {
    if (!res?.auth_required) showToast(res?.error || "Не удалось загрузить профиль", true);
    closeProfileModal();
    return;
  }
  renderProfileModal(res.profile);
}

function closeProfileModal() {
  const modal = $("profileModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function handleTransferCoins() {
  if (isProfileActionBusy || !activeProfileUsername) return;
  const amount = Number($("transferAmountInput")?.value);
  if (!Number.isInteger(amount) || amount <= 0) {
    showToast("Введи целую сумму больше 0", true);
    return;
  }
  isProfileActionBusy = true;
  const btn = $("transferCoinsBtn");
  if (btn) btn.disabled = true;
  try {
    const res = await callApi("transfer_coins", activeProfileUsername, amount);
    if (!res || !res.ok) {
      if (!res?.auth_required) showToast(res?.error || "Ошибка перевода", true);
      return;
    }
    $("transferAmountInput").value = "";
    if (res.balance !== undefined && res.balance !== null) {
      updateBalanceDisplays(res.balance);
    }
    showToast(res.message);
    await openProfileModal(activeProfileUsername);
  } finally {
    isProfileActionBusy = false;
    if (btn) btn.disabled = false;
  }
}

async function handleSendCrateGift() {
  if (isProfileActionBusy || !activeProfileUsername) return;
  const crateType = $("giftCrateTypeSelect")?.value || "common";
  const message = ($("giftMessageInput")?.value || "").trim();
  isProfileActionBusy = true;
  const btn = $("sendCrateGiftBtn");
  if (btn) btn.disabled = true;
  try {
    const res = await callApi("gift_crate", activeProfileUsername, crateType, message);
    if (!res || !res.ok) {
      if (!res?.auth_required) showToast(res?.error || "Не удалось отправить подарок", true);
      return;
    }
    $("giftMessageInput").value = "";
    if (res.balance !== undefined && res.balance !== null) {
      updateBalanceDisplays(res.balance);
    }
    showToast(res.message);
  } finally {
    isProfileActionBusy = false;
    if (btn) btn.disabled = false;
  }
}

// --- Подарки ---
function updateGiftsBadge(count) {
  const badge = $("giftsCountBadge");
  if (!badge) return;
  badge.textContent = String(count);
  badge.classList.toggle("hidden", count <= 0);
}

function renderGiftsModalList() {
  const list = $("giftsList");
  if (!list) return;
  list.innerHTML = "";

  if (!cachedGifts.length) {
    list.innerHTML = `<div class="hint">Входящих подарков пока нет.</div>`;
    return;
  }

  cachedGifts.forEach((g) => {
    const crateTitle = g.crate_type === "ender" ? "Эндер-сундук" : "Обычный сундук";
    const row = document.createElement("div");
    row.className = "list-item";
    row.innerHTML = `
      <div>
        <strong>${escapeHtml(crateTitle)}</strong>
        <div class="hint">От: <strong>${escapeHtml(g.sender)}</strong>${g.message ? ` — «${escapeHtml(g.message)}»` : ""}</div>
      </div>
      <button class="btn primary btn-sm" data-open-gift="1" type="button" ${isGiftOpenBusy ? "disabled" : ""}>Открыть</button>
    `;

    const btn = row.querySelector('[data-open-gift="1"]');
    btn.onclick = async () => {
      if (isGiftOpenBusy) return;
      isGiftOpenBusy = true;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span>`;
      try {
        const res = await callApi("open_crate_gift", g.id);
        if (!res || !res.ok) {
          if (!res?.auth_required) showToast(res?.error || "Не удалось открыть подарок", true);
          return;
        }
        closeGiftsModal();
        openCrateResultModal(res.crate_type || "common", res.drops || []);
        await Promise.all([loadGifts(false), loadMarket()]);
      } finally {
        isGiftOpenBusy = false;
      }
    };
    list.appendChild(row);
  });
}

async function loadGifts(showError = false) {
  const res = await callApi("get_crate_gifts");
  if (res && res.ok) {
    cachedGifts = res.gifts || [];
    prevPendingGiftsCount = cachedGifts.length;
    updateGiftsBadge(cachedGifts.length);
    renderGiftsModalList();
  } else if (showError && res?.error && !res.auth_required) {
    showToast(res.error, true);
  }
}

function openGiftsModal() {
  const modal = $("giftsModal");
  if (!modal) return;
  renderGiftsModalList();
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  loadGifts(true);
}

function closeGiftsModal() {
  const modal = $("giftsModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

// --- Рейтинг и лента событий ---
function renderLeaderboard(players) {
  const list = $("leaderboardList");
  if (!list) return;
  list.innerHTML = "";

  if (!players || !players.length) {
    list.innerHTML = `<div class="hint">Рейтинг пока пуст.</div>`;
    return;
  }

  players.forEach((p, idx) => {
    const rank = idx + 1;
    const rankClass = rank <= 3 ? ` top-${rank}` : "";
    const status = p.status || "offline";
    const row = document.createElement("div");
    row.className = "leader-row";
    row.innerHTML = `
      <div class="leader-left">
        <div class="leader-rank${rankClass}">#${rank}</div>
        <div>
          <div class="friend-name-row">
            <span class="status-dot ${escapeHtml(status)}"></span>
            <strong>${escapeHtml(p.username)}</strong>
          </div>
          <div class="leader-meta">
            Достижения: ${p.achievements_count}/${p.total_achievements_count} · ${p.days} сут. · Квестов: ${p.quests_completed}
          </div>
        </div>
      </div>
      <div class="price-tag">${renderCoinIconHtml(true)}<span>${p.balance}</span></div>
    `;
    row.onclick = () => openProfileModal(p.username);
    list.appendChild(row);
  });
}

function renderSocialEvents(events) {
  const list = $("socialEventsList");
  if (!list) return;
  list.innerHTML = "";

  if (!events || !events.length) {
    list.innerHTML = `<div class="hint">Событий пока нет — открывай сундуки и выполняй достижения!</div>`;
    return;
  }

  events.forEach((ev) => {
    const row = document.createElement("div");
    row.className = `event-row type-${escapeHtml(ev.event_type || "info")}`;
    row.innerHTML = `
      <div class="event-text"><strong>${escapeHtml(ev.username)}</strong> ${escapeHtml(ev.title)}</div>
      <div class="event-time">${escapeHtml(formatEventTime(ev.created_at))}</div>
    `;
    list.appendChild(row);
  });
}

async function loadSocialTab() {
  const [lbRes, evRes] = await Promise.all([
    callApi("get_leaderboard"),
    callApi("get_social_events"),
  ]);
  if (lbRes && lbRes.ok) renderLeaderboard(lbRes.leaderboard);
  if (evRes && evRes.ok) renderSocialEvents(evRes.events);
}

// --- Всплывающие подсказки (инвентарь и достижения) ---
function showMcTooltip(e, item) {
  const tip = $("mcTooltip");
  if (!tip) return;
  tip.innerHTML = `
    <div class="mc-tooltip-title">${escapeHtml(item.name)}${item.count > 1 ? ` ×${item.count}` : ""}</div>
    ${item.nbt_summary ? `<div class="mc-tooltip-ench">${escapeHtml(item.nbt_summary)}</div>` : ""}
    <div class="mc-tooltip-sub">Нажми, чтобы выставить на рынок</div>
  `;
  tip.classList.add("show");
  moveMcTooltip(e);
}

function showAchievementTooltip(e, achievement) {
  const tip = $("mcTooltip");
  if (!tip) return;
  const desc =
    achievement.desc ||
    ACHIEVEMENT_DESCRIPTIONS[achievement.id] ||
    "Выполни условие достижения на острове Skyblock.";
  const statusText = achievement.claimed ? "Получено" : "Не выполнено";
  tip.innerHTML = `
    <div class="mc-tooltip-title">${escapeHtml(achievement.title)}</div>
    <div class="mc-tooltip-desc">${escapeHtml(desc)}</div>
    <div class="mc-tooltip-sub${achievement.claimed ? " ok" : ""}">
      Награда: +${escapeHtml(achievement.reward)} монет · ${statusText}
    </div>
  `;
  tip.classList.add("show");
  moveMcTooltip(e);
}

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatChangelogHtml(text) {
  const safe = escapeHtml(text || "").trim();
  return safe ? safe.replace(/\r?\n/g, "<br>") : "";
}

function showVersionTooltip(e) {
  const tip = $("mcTooltip");
  if (!tip) return;
  const ver =
    appUpdateInfo.localVersion ||
    ($("appVersionText")?.textContent || "").replace(/^v/i, "").trim();
  const changelog =
    appUpdateInfo.localChangelog ||
    (!appUpdateInfo.updateAvailable ? appUpdateInfo.remoteChangelog : "");
  const descHtml = changelog
    ? formatChangelogHtml(changelog)
    : "Описание изменений для этой версии не указано.";
  const statusLine =
    appUpdateInfo.updateAvailable && appUpdateInfo.remoteVersion
      ? `Доступна новая версия v${escapeHtml(appUpdateInfo.remoteVersion)} · Нажми, чтобы проверить`
      : "Нажми, чтобы проверить обновления";

  tip.innerHTML = `
    <div class="mc-tooltip-title">Версия v${escapeHtml(ver || "—")}</div>
    <div class="mc-tooltip-desc">${descHtml}</div>
    <div class="mc-tooltip-sub${appUpdateInfo.updateAvailable ? "" : " ok"}">${statusLine}</div>
  `;
  tip.classList.add("show");
  moveMcTooltip(e);
}

function showUpdateBtnTooltip(e) {
  const tip = $("mcTooltip");
  if (!tip || !appUpdateInfo.updateAvailable) return;
  const descHtml = appUpdateInfo.remoteChangelog
    ? formatChangelogHtml(appUpdateInfo.remoteChangelog)
    : "Нажми, чтобы скачать и установить обновление.";
  tip.innerHTML = `
    <div class="mc-tooltip-title">Новое в v${escapeHtml(appUpdateInfo.remoteVersion)}</div>
    <div class="mc-tooltip-desc">${descHtml}</div>
    <div class="mc-tooltip-sub">Нажми, чтобы обновить и перезапустить</div>
  `;
  tip.classList.add("show");
  moveMcTooltip(e);
}

function moveMcTooltip(e) {
  const tip = $("mcTooltip");
  if (!tip) return;
  const pad = 14;
  let x = e.clientX + pad;
  let y = e.clientY + pad;
  const rect = tip.getBoundingClientRect();
  if (x + rect.width > window.innerWidth - 10) x = e.clientX - rect.width - pad;
  if (y + rect.height > window.innerHeight - 10) y = e.clientY - rect.height - pad;
  if (x < 10) x = 10;
  if (y < 10) y = 10;
  tip.style.left = `${x}px`;
  tip.style.top = `${y}px`;
}

function hideMcTooltip() {
  $("mcTooltip")?.classList.remove("show");
}

// --- Инвентарь Skyblock в стиле Minecraft ---
function createMcSlotElement(item, placeholderText = "") {
  const slot = document.createElement("div");
  slot.className = "mc-slot";

  if (!item) {
    if (placeholderText) {
      slot.innerHTML = `<span class="mc-armor-placeholder">${escapeHtml(placeholderText)}</span>`;
    }
    return slot;
  }

  slot.classList.add("has-item");
  if (isEnchantedItem(item.id, item.damage, item.nbt_json)) {
    slot.classList.add("enchanted");
  }

  const rel = getItemTextureRel(item.id, item.damage);
  const iconUrl = rel ? `${TEX_BASE}${rel}` : FALLBACK_ICON_SVG;
  slot.innerHTML = `
    <img class="mc-slot-img" src="${iconUrl}" alt=""
         onerror="handleTexError(this, '${rel}', '${FALLBACK_ICON_SVG}')" />
    ${item.count > 1 ? `<span class="mc-slot-count">${item.count}</span>` : ""}
  `;

  slot.addEventListener("mouseenter", (e) => showMcTooltip(e, item));
  slot.addEventListener("mousemove", moveMcTooltip);
  slot.addEventListener("mouseleave", hideMcTooltip);
  slot.addEventListener("click", () => {
    hideMcTooltip();
    openSellModal(item);
  });

  return slot;
}

function renderMinecraftInventory(items) {
  const armorGrid = $("mcArmorGrid");
  const mainGrid = $("mcMainGrid");
  const hotbarGrid = $("mcHotbarGrid");
  if (!armorGrid || !mainGrid || !hotbarGrid) return;

  const bySlot = new Map();
  (items || []).forEach((it) => bySlot.set(Number(it.slot), it));

  armorGrid.innerHTML = "";
  const armorSlots = [
    { slot: 103, label: "Шлем" },
    { slot: 102, label: "Грудь" },
    { slot: 101, label: "Ноги" },
    { slot: 100, label: "Боты" },
  ];
  armorSlots.forEach((a) => {
    armorGrid.appendChild(createMcSlotElement(bySlot.get(a.slot), a.label));
  });

  mainGrid.innerHTML = "";
  for (let s = 9; s <= 35; s++) {
    mainGrid.appendChild(createMcSlotElement(bySlot.get(s)));
  }

  hotbarGrid.innerHTML = "";
  for (let s = 0; s <= 8; s++) {
    hotbarGrid.appendChild(createMcSlotElement(bySlot.get(s)));
  }
}

async function syncSkyblockInventory() {
  const hint = $("invHint");
  if (!currentConfig.game_dir) {
    renderMinecraftInventory([]);
    if (hint) hint.textContent = "Укажи папку с игрой во вкладке «Игра», чтобы увидеть инвентарь.";
    return;
  }

  const worldsRes = await callApi("list_worlds");
  if (!worldsRes.ok) {
    renderMinecraftInventory([]);
    if (hint) hint.textContent = worldsRes.error;
    return;
  }

  const worlds = worldsRes.worlds || [];
  const sb = worlds.find((w) => w.folder === activeWorldFolder) || worlds[0];
  if (!sb || !sb.players || !sb.players.length) {
    activePlayerUid = null;
    renderMinecraftInventory([]);
    if (hint) hint.textContent = "Зайди в мир Skyblock один раз и сохрани его, чтобы появился инвентарь.";
    return;
  }

  activeWorldFolder = sb.folder;
  activePlayerUid = sb.default_player || sb.players[0];

  const invRes = await callApi("get_world_inventory", activeWorldFolder, activePlayerUid);
  if (invRes.ok) {
    renderMinecraftInventory(invRes.items || []);
    if (hint) {
      hint.textContent =
        invRes.items && invRes.items.length
          ? "Нажми на любой предмет, чтобы выставить его на рынок (игра должна быть закрыта)."
          : "Инвентарь острова пока пуст.";
    }
  } else {
    renderMinecraftInventory([]);
    if (hint) hint.textContent = invRes.error;
  }
}

// --- Модалка продажи на рынок ---
function openSellModal(item) {
  const modal = $("sellModal");
  if (!modal) return;
  pendingSellItem = item;

  $("sellItemIcon").innerHTML = renderItemIconHtml(item.id, item.damage, item.nbt_json);
  $("sellItemName").textContent = item.name;
  const parts = [`В слоте: ${item.count} шт.`];
  if (item.nbt_summary) parts.unshift(item.nbt_summary);
  $("sellItemMeta").textContent = parts.join(" · ");

  const countInput = $("sellCountInput");
  const priceInput = $("sellPriceInput");
  countInput.max = item.count;
  countInput.value = item.count;
  priceInput.value = "10";

  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  setTimeout(() => priceInput.focus(), 120);
}

function closeSellModal() {
  const modal = $("sellModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
  pendingSellItem = null;
}

async function handleConfirmSell() {
  if (!pendingSellItem || !activePlayerUid) return;
  const count = Number($("sellCountInput")?.value);
  const price = Number($("sellPriceInput")?.value);

  if (!count || count < 1 || count > pendingSellItem.count) {
    showToast(`Укажи количество от 1 до ${pendingSellItem.count}`, true);
    return;
  }
  if (!price || price <= 0) {
    showToast("Укажи положительную цену", true);
    return;
  }

  const btn = $("sellConfirmBtn");
  btn.disabled = true;
  try {
    const res = await callApi(
      "market_sell_item",
      activeWorldFolder,
      activePlayerUid,
      pendingSellItem.id,
      count,
      price,
      pendingSellItem.damage,
      pendingSellItem.nbt_json || ""
    );
    if (res.ok) {
      closeSellModal();
      showToast(res.message);
      syncSkyblockInventory();
      loadMarket();
    } else if (!res.auth_required) {
      showToast(res.error, true);
    }
  } finally {
    btn.disabled = false;
  }
}

// --- Облачный рынок и доставка (с защитой от повторных кликов) ---
function updateBalanceDisplays(balance) {
  const b1 = $("gameBalance");
  const b2 = $("marketBalance");
  const b3 = $("socialBalance");
  if (b1) b1.textContent = balance;
  if (b2) b2.textContent = balance;
  if (b3) b3.textContent = balance;
}

function updateDeliveryBadge(count) {
  const badge = $("deliveryCountBadge");
  if (!badge) return;
  badge.textContent = String(count);
  badge.classList.toggle("hidden", count <= 0);
}

function setDeliveryBusy(busy, message = "Выдаём предметы в мир, подожди...") {
  isDeliveryBusy = busy;

  const progressBar = $("deliveryProgressBar");
  const progressText = $("deliveryProgressText");
  if (progressBar) progressBar.classList.toggle("hidden", !busy);
  if (progressText) progressText.textContent = message;

  const openBtn = $("openDeliveryModalBtn");
  if (openBtn) openBtn.disabled = busy;

  const claimAllBtn = $("deliveryClaimAllBtn");
  if (claimAllBtn) {
    claimAllBtn.disabled = busy || !cachedDeliveries.length;
    claimAllBtn.innerHTML = busy
      ? `<span class="spinner"></span><span>Выдаём в мир...</span>`
      : "Забрать всё в мир";
  }

  const crateClaimBtn = $("crateClaimAllBtn");
  if (crateClaimBtn) {
    crateClaimBtn.disabled = busy;
    crateClaimBtn.innerHTML = busy
      ? `<span class="spinner"></span><span>Выдаём в мир...</span>`
      : "Забрать всё в мир";
  }

  document.querySelectorAll("#deliveryList button[data-claim-one='1']").forEach((btn) => {
    btn.disabled = busy;
  });
}

function renderDeliveryModalList() {
  const list = $("deliveryList");
  const claimAllBtn = $("deliveryClaimAllBtn");
  if (!list) return;

  list.innerHTML = "";
  if (!cachedDeliveries.length) {
    list.innerHTML = `<div class="hint">Сейчас нет предметов, ожидающих доставки.</div>`;
    if (claimAllBtn) claimAllBtn.disabled = true;
    return;
  }
  if (claimAllBtn) claimAllBtn.disabled = isDeliveryBusy;

  cachedDeliveries.forEach((d) => {
    const row = document.createElement("div");
    row.className = "list-item";
    row.innerHTML = `
      <div class="list-item-main">
        ${renderItemIconHtml(d.item_id, d.damage, d.nbt_json)}
        <div>
          <strong>${escapeHtml(d.item_name)}</strong> <span class="hint">×${d.count}</span>
          ${d.nbt_summary ? `<div class="hint" style="color:#c084fc;">${escapeHtml(d.nbt_summary)}</div>` : ""}
        </div>
      </div>
      <button class="btn secondary" data-claim-one="1" type="button" ${isDeliveryBusy ? "disabled" : ""}>Забрать</button>
    `;

    const btn = row.querySelector('[data-claim-one="1"]');
    btn.onclick = async () => {
      if (isDeliveryBusy) return;
      setDeliveryBusy(true, `Доставляем «${d.item_name}» в мир...`);
      btn.innerHTML = `<span class="spinner"></span>`;
      try {
        if (!activePlayerUid) {
          await syncSkyblockInventory();
        }
        if (!activePlayerUid) {
          showToast("Сначала зайди в мир Skyblock один раз, чтобы создался профиль", true);
          return;
        }
        const claimRes = await callApi(
          "market_claim_delivery",
          d.id,
          activeWorldFolder,
          activePlayerUid,
          d.item_id,
          d.count,
          d.damage,
          d.nbt_json || ""
        );
        if (claimRes.ok) {
          showToast(claimRes.message);
          await loadMarket();
          await syncSkyblockInventory();
          loadQuests();
        } else if (!claimRes.auth_required) {
          showToast(claimRes.error, true);
        }
      } finally {
        setDeliveryBusy(false);
      }
    };
    list.appendChild(row);
  });
}

function openDeliveryModal() {
  if (isDeliveryBusy) return;
  loadMarket();
  const modal = $("deliveryModal");
  if (!modal) return;
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
}

function closeDeliveryModal() {
  if (isDeliveryBusy) return;
  const modal = $("deliveryModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function loadMarket() {
  const res = await callApi("market_status");
  if (!res.ok) {
    if (!res.auth_required) showToast(res.error, true);
    return;
  }

  updateBalanceDisplays(res.balance);
  applyCratesConfig(res.crates, res.crate_chances);
  cachedDeliveries = res.deliveries || [];
  updateDeliveryBadge(cachedDeliveries.length);
  renderDeliveryModalList();

  const listingsEl = $("marketListings");
  if (listingsEl) {
    listingsEl.innerHTML = "";
    const listings = res.listings || [];
    if (!listings.length) {
      listingsEl.innerHTML = `<div class="hint">На рынке пока нет активных лотов.</div>`;
    } else {
      listings.forEach((lot) => {
        const card = document.createElement("div");
        card.className = "market-card";
        card.innerHTML = `
          <div class="market-card-top">
            ${renderItemIconHtml(lot.item_id, lot.damage, lot.nbt_json)}
            <div>
              <div class="market-card-title">${escapeHtml(lot.item_name)} <span class="hint">×${lot.count}</span></div>
              <div class="market-card-seller">${escapeHtml(lot.seller)}</div>
            </div>
          </div>
          ${lot.nbt_summary ? `<div class="market-card-ench">${escapeHtml(lot.nbt_summary)}</div>` : ""}
          <div class="market-card-bottom">
            <div class="price-tag">${renderCoinIconHtml(true)}<span>${lot.price}</span></div>
            <button class="btn primary" type="button">Купить</button>
          </div>
        `;
        card.querySelector("button").onclick = async () => {
          const buyRes = await callApi("market_buy_listing", lot.id);
          if (buyRes.ok) {
            showToast(buyRes.message);
            loadMarket();
          } else if (!buyRes.auth_required) {
            showToast(buyRes.error, true);
          }
        };
        listingsEl.appendChild(card);
      });
    }
  }
}

// --- Кейсы: анимация и выдача ---
function mountCratePreviews() {
  const commonEl = $("commonCratePreview");
  const enderEl = $("enderCratePreview");
  if (commonEl) commonEl.innerHTML = getChestSvg("common");
  if (enderEl) enderEl.innerHTML = getChestSvg("ender");
}

function getBestRarity(drops) {
  let best = "common";
  for (const d of drops) {
    if ((RARITY_ORDER[d.rarity] || 0) > (RARITY_ORDER[best] || 0)) {
      best = d.rarity;
    }
  }
  return best;
}

function revealCrateDrops(crateType, drops) {
  clearTimeout(crateAnimTimer);
  crateAnimTimer = null;
  pendingCrateDrops = null;

  const stage = $("crateStage");
  const list = $("crateDropsList");
  const title = $("crateModalTitle");
  const actions = $("crateModalActions");

  if (stage) {
    stage.classList.remove("is-shaking");
    stage.classList.add("is-opened", "compact");
  }
  if (title) {
    title.textContent = crateType === "ender" ? "Эндер-сундук открыт!" : "Обычный сундук открыт!";
  }
  if (actions) actions.style.visibility = "visible";

  if (!list) return;
  list.innerHTML = "";
  drops.forEach((d, idx) => {
    const card = document.createElement("div");
    card.className = `drop-item rarity-${escapeHtml(d.rarity)}`;
    card.style.animationDelay = `${idx * 70}ms`;
    card.innerHTML = `
      ${renderItemIconHtml(d.item_id, d.damage || 0, d.nbt_json)}
      <div class="drop-info">
        <div class="drop-rarity">${escapeHtml(RARITY_LABELS[d.rarity] || d.rarity)}</div>
        <div><strong>${escapeHtml(d.name)}</strong> <span class="hint">×${d.count}</span></div>
      </div>
    `;
    list.appendChild(card);
  });
}

function openCrateResultModal(crateType, drops) {
  const modal = $("crateModal");
  const stage = $("crateStage");
  const modelWrap = $("crateModalModel");
  const list = $("crateDropsList");
  const title = $("crateModalTitle");
  const actions = $("crateModalActions");
  if (!modal || !list) return;

  clearTimeout(crateAnimTimer);
  pendingCrateDrops = { crateType, drops };

  const bestRarity = getBestRarity(drops);
  title.textContent = crateType === "ender" ? "Открываем Эндер-сундук..." : "Открываем сундук...";
  list.innerHTML = "";
  if (actions) actions.style.visibility = "hidden";

  if (modelWrap) modelWrap.innerHTML = getChestSvg(crateType);
  if (stage) {
    stage.className = `crate-stage rarity-${bestRarity}`;
    void stage.offsetWidth;
    stage.classList.add("is-shaking");
  }

  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");

  crateAnimTimer = setTimeout(() => {
    revealCrateDrops(crateType, drops);
  }, 880);
}

function closeCrateModal() {
  if (isDeliveryBusy) return;
  clearTimeout(crateAnimTimer);
  crateAnimTimer = null;
  pendingCrateDrops = null;
  const modal = $("crateModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function handleOpenCrate(crateType, btnEl) {
  if (btnEl) btnEl.disabled = true;
  try {
    const res = await callApi("market_open_crate", crateType);
    if (!res.ok) {
      if (!res.auth_required) showToast(res.error, true);
      return;
    }
    updateBalanceDisplays(res.balance);
    openCrateResultModal(crateType, res.drops || []);
    loadMarket();
  } finally {
    if (btnEl) btnEl.disabled = false;
  }
}

async function handleClaimAllDeliveries() {
  if (isDeliveryBusy) return;
  setDeliveryBusy(true, "Доставляем все предметы в мир, подожди...");
  try {
    if (!activePlayerUid) {
      await syncSkyblockInventory();
    }
    if (!activePlayerUid) {
      showToast("Сначала зайди в мир Skyblock один раз, чтобы создался профиль", true);
      return;
    }
    const res = await callApi("market_claim_all_deliveries", activeWorldFolder, activePlayerUid);
    if (res.ok) {
      showToast(res.message);
      setDeliveryBusy(false);
      closeCrateModal();
      closeDeliveryModal();
      await loadMarket();
      await syncSkyblockInventory();
      loadQuests();
    } else if (!res.auth_required) {
      showToast(res.error, true);
      await loadMarket();
      await syncSkyblockInventory();
    }
  } finally {
    setDeliveryBusy(false);
  }
}

// --- Защищённый сброс острова ---
function openResetModal() {
  const modal = $("resetModal");
  const input = $("resetConfirmInput");
  const btn = $("resetConfirmBtn");
  if (!modal || !input || !btn) return;
  input.value = "";
  btn.disabled = true;
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  setTimeout(() => input.focus(), 120);
}

function closeResetModal() {
  const modal = $("resetModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function handleConfirmResetIsland() {
  const btn = $("resetConfirmBtn");
  btn.disabled = true;
  try {
    const res = await callApi("reset_skyblock_world");
    if (res.ok) {
      closeResetModal();
      showToast("Остров пересоздан из чистого шаблона");
      await syncSkyblockInventory();
      loadQuests();
      autoSyncWorldProgress(true);
    } else {
      showToast(res.error || "Не удалось пересоздать остров", true);
    }
  } finally {
    btn.disabled = false;
  }
}

// --- Статус RadminVPN ---
function applyRadminStatusToPill(res) {
  const pill = $("radminPill");
  if (!pill || !res) return;
  if (res.connected) {
    pill.textContent = `RadminVPN: ${res.ip}`;
    pill.classList.add("ok");
  } else if (res.running) {
    pill.textContent = "RadminVPN: нет сети";
    pill.classList.remove("ok");
  } else {
    pill.textContent = "RadminVPN: выкл. (нажми)";
    pill.classList.remove("ok");
  }
}

async function updateRadminPill() {
  try {
    const res = await window.pywebview.api.get_radmin_status();
    applyRadminStatusToPill(res);
  } catch {
    // игнорируем временные ошибки
  }
}

// --- Автообновление лаунчера с GitHub ---
async function checkAppUpdate(showUpToDateToast = false) {
  if (typeof window.pywebview?.api?.check_update !== "function") return;
  try {
    const res = await window.pywebview.api.check_update();
    if (!res) return;

    const localVer = res.local_version || appUpdateInfo.localVersion;
    const remoteVer = res.remote_version || localVer;
    const localChangelog =
      res.local_changelog !== undefined ? String(res.local_changelog || "") : appUpdateInfo.localChangelog;
    const remoteChangelog =
      res.changelog !== undefined ? String(res.changelog || "") : "";
    const hasUpdate = Boolean(res.ok && res.update_available);

    appUpdateInfo = {
      localVersion: localVer,
      localChangelog: localChangelog || (!hasUpdate && res.ok ? remoteChangelog : ""),
      remoteVersion: remoteVer,
      remoteChangelog,
      updateAvailable: hasUpdate,
      checked: true,
    };

    const verEl = $("appVersionText");
    if (verEl && localVer) {
      verEl.textContent = `v${localVer}`;
      verEl.removeAttribute("title");
    }

    const btn = $("updateAppBtn");
    if (btn && hasUpdate) {
      btn.textContent = `Обновить до v${remoteVer}`;
      btn.removeAttribute("title");
      btn.classList.remove("hidden");
      if (showUpToDateToast) {
        showToast(`Доступно обновление v${remoteVer}`);
      }
    } else if (btn) {
      btn.classList.add("hidden");
      if (showUpToDateToast) {
        if (res.ok) {
          showToast(`Установлена последняя версия v${localVer}`);
        } else if (res.error) {
          showToast(res.error, true);
        }
      }
    }
  } catch {
    if (showUpToDateToast) {
      showToast("Не удалось проверить обновления", true);
    }
  }
}

async function handleApplyUpdate() {
  if (isUpdatingApp) return;
  if (typeof window.pywebview?.api?.apply_update !== "function") return;
  isUpdatingApp = true;
  hideMcTooltip();

  const btn = $("updateAppBtn");
  const prevText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>Обновление...</span>`;
  }

  try {
    const res = await window.pywebview.api.apply_update();
    if (res && res.ok) {
      showToast(res.message || "Обновление установлено! Перезапуск...");
    } else {
      showToast(res?.error || "Не удалось обновить лаунчер", true);
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText;
      }
      isUpdatingApp = false;
    }
  } catch (err) {
    showToast(`Ошибка обновления: ${err}`, true);
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevText;
    }
    isUpdatingApp = false;
  }
}

// --- События ---
function bindEvents() {
  setupTabs();
  initStatIcons();
  initCoinIcons();
  mountCratePreviews();

  $("syncStatsBtn")?.addEventListener("click", handleSyncStats);
  $("chooseDirBtn")?.addEventListener("click", handleChooseGameDir);
  $("launchBtn")?.addEventListener("click", handleLaunchGame);
  document.querySelectorAll("#worldModeToggle .mode-btn").forEach((btn) => {
    btn.addEventListener("click", () => setWorldMode(btn.dataset.mode === "online", true));
  });

  // Друзья, игроки сети и Radmin
  $("openNetworkPlayersBtn")?.addEventListener("click", openNetworkPlayersModal);
  $("refreshFriendsBtn")?.addEventListener("click", () => sendHeartbeatAndRefresh());
  $("networkPlayersModalClose")?.addEventListener("click", closeNetworkPlayersModal);
  $("networkPlayersCloseBtn")?.addEventListener("click", closeNetworkPlayersModal);
  $("networkPlayersRefreshBtn")?.addEventListener("click", () => loadNetworkPlayers(true));
  $("networkPlayersSearch")?.addEventListener("input", renderNetworkPlayersModal);
  $("networkPlayersModal")?.addEventListener("click", (e) => {
    if (e.target.id === "networkPlayersModal") closeNetworkPlayersModal();
  });

  $("copyRadminNameBtn")?.addEventListener("click", () =>
    copyText(radminNetworkInfo.name || "", "Имя сети")
  );
  $("copyRadminPassBtn")?.addEventListener("click", () =>
    copyText(radminNetworkInfo.password || "", "Пароль сети")
  );

  // Профиль игрока
  $("profileModalClose")?.addEventListener("click", closeProfileModal);
  $("profileCloseBtn")?.addEventListener("click", closeProfileModal);
  $("transferCoinsBtn")?.addEventListener("click", handleTransferCoins);
  $("sendCrateGiftBtn")?.addEventListener("click", handleSendCrateGift);
  $("profileModal")?.addEventListener("click", (e) => {
    if (e.target.id === "profileModal") closeProfileModal();
  });

  // Подарки
  $("openGiftsModalBtn")?.addEventListener("click", openGiftsModal);
  $("giftsModalClose")?.addEventListener("click", closeGiftsModal);
  $("giftsCloseBtn")?.addEventListener("click", closeGiftsModal);
  $("giftsRefreshBtn")?.addEventListener("click", () => loadGifts(true));
  $("giftsModal")?.addEventListener("click", (e) => {
    if (e.target.id === "giftsModal") closeGiftsModal();
  });

  // Рейтинг и события
  $("refreshSocialBtn")?.addEventListener("click", loadSocialTab);

  const updateBtn = $("updateAppBtn");
  if (updateBtn) {
    updateBtn.addEventListener("click", handleApplyUpdate);
    updateBtn.addEventListener("mouseenter", showUpdateBtnTooltip);
    updateBtn.addEventListener("mousemove", moveMcTooltip);
    updateBtn.addEventListener("mouseleave", hideMcTooltip);
  }
  const appVerEl = $("appVersionText");
  if (appVerEl) {
    appVerEl.addEventListener("mouseenter", showVersionTooltip);
    appVerEl.addEventListener("mousemove", moveMcTooltip);
    appVerEl.addEventListener("mouseleave", hideMcTooltip);
    appVerEl.addEventListener("click", () => checkAppUpdate(true));
  }

  // Авторизация
  $("logoutBtn")?.addEventListener("click", handleLogout);
  $("authForm")?.addEventListener("submit", handleAuthSubmit);
  document.querySelectorAll(".auth-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => setAuthMode(btn.dataset.authMode));
  });

  // Скины
  $("openSkinModalBtn")?.addEventListener("click", openSkinModal);
  $("skinModalClose")?.addEventListener("click", closeSkinModal);
  $("skinModalDoneBtn")?.addEventListener("click", closeSkinModal);
  $("uploadSkinBtn")?.addEventListener("click", handleUploadSkin);
  $("skinModal")?.addEventListener("click", (e) => {
    if (e.target.id === "skinModal") closeSkinModal();
  });

  $("refreshMarketBtn")?.addEventListener("click", () => {
    loadMarket();
    syncSkyblockInventory();
  });
  $("refreshInvBtn")?.addEventListener("click", syncSkyblockInventory);

  const radminPill = $("radminPill");
  if (radminPill) {
    radminPill.style.cursor = "pointer";
    radminPill.addEventListener("click", async () => {
      const res = await window.pywebview.api.start_radmin();
      if (res.error) showToast(res.error, true);
      else if (res.message) showToast(res.message);
      updateRadminPill();
    });
  }

  // Доставка
  $("openDeliveryModalBtn")?.addEventListener("click", openDeliveryModal);
  $("deliveryModalClose")?.addEventListener("click", closeDeliveryModal);
  $("deliveryCloseBtn")?.addEventListener("click", closeDeliveryModal);
  $("deliveryClaimAllBtn")?.addEventListener("click", handleClaimAllDeliveries);
  $("deliveryModal")?.addEventListener("click", (e) => {
    if (e.target.id === "deliveryModal") closeDeliveryModal();
  });

  // Квесты
  $("openQuestsModalBtn")?.addEventListener("click", openQuestsModal);
  $("questsModalClose")?.addEventListener("click", closeQuestsModal);
  $("questsCloseBtn")?.addEventListener("click", closeQuestsModal);
  $("questsRefreshBtn")?.addEventListener("click", () => loadQuests(true));
  $("questsModal")?.addEventListener("click", (e) => {
    if (e.target.id === "questsModal") closeQuestsModal();
  });

  // Достижения
  $("openAchievementsTile")?.addEventListener("click", openAchievementsModal);
  $("achievementsModalClose")?.addEventListener("click", closeAchievementsModal);
  $("achievementsCloseBtn")?.addEventListener("click", closeAchievementsModal);
  $("achievementsModal")?.addEventListener("click", (e) => {
    if (e.target.id === "achievementsModal") closeAchievementsModal();
  });

  // Модалка продажи
  $("sellModalClose")?.addEventListener("click", closeSellModal);
  $("sellCancelBtn")?.addEventListener("click", closeSellModal);
  $("sellConfirmBtn")?.addEventListener("click", handleConfirmSell);
  $("sellCountMaxBtn")?.addEventListener("click", () => {
    if (pendingSellItem) $("sellCountInput").value = pendingSellItem.count;
  });
  $("sellModal")?.addEventListener("click", (e) => {
    if (e.target.id === "sellModal") closeSellModal();
  });

  // Кейсы
  const openCommonBtn = $("openCommonCrateBtn");
  if (openCommonBtn) {
    openCommonBtn.addEventListener("click", () => handleOpenCrate("common", openCommonBtn));
  }
  const openEnderBtn = $("openEnderCrateBtn");
  if (openEnderBtn) {
    openEnderBtn.addEventListener("click", () => handleOpenCrate("ender", openEnderBtn));
  }
  $("crateStage")?.addEventListener("click", () => {
    if (pendingCrateDrops) {
      revealCrateDrops(pendingCrateDrops.crateType, pendingCrateDrops.drops);
    }
  });
  $("crateClaimAllBtn")?.addEventListener("click", handleClaimAllDeliveries);
  $("crateKeepBtn")?.addEventListener("click", () => {
    closeCrateModal();
    loadMarket();
  });
  $("crateModalClose")?.addEventListener("click", closeCrateModal);
  $("crateModal")?.addEventListener("click", (e) => {
    if (e.target.id === "crateModal") closeCrateModal();
  });

  // Защищённый сброс острова
  $("openResetModalBtn")?.addEventListener("click", openResetModal);
  $("resetModalClose")?.addEventListener("click", closeResetModal);
  $("resetCancelBtn")?.addEventListener("click", closeResetModal);
  $("resetModal")?.addEventListener("click", (e) => {
    if (e.target.id === "resetModal") closeResetModal();
  });
  $("resetConfirmInput")?.addEventListener("input", (e) => {
    const ok = e.target.value.trim().toUpperCase() === "СБРОС";
    $("resetConfirmBtn").disabled = !ok;
  });
  $("resetConfirmBtn")?.addEventListener("click", handleConfirmResetIsland);

  // Мгновенная проверка сохранения мира и статусов при возврате в окно лаунчера
  window.addEventListener("focus", () => {
    autoSyncWorldProgress(false);
    sendHeartbeatAndRefresh();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if ($("skinModal")?.classList.contains("open")) closeSkinModal();
    if ($("sellModal")?.classList.contains("open")) closeSellModal();
    if ($("crateModal")?.classList.contains("open")) closeCrateModal();
    if ($("deliveryModal")?.classList.contains("open")) closeDeliveryModal();
    if ($("questsModal")?.classList.contains("open")) closeQuestsModal();
    if ($("achievementsModal")?.classList.contains("open")) closeAchievementsModal();
    if ($("resetModal")?.classList.contains("open")) closeResetModal();
    if ($("networkPlayersModal")?.classList.contains("open")) closeNetworkPlayersModal();
    if ($("profileModal")?.classList.contains("open")) closeProfileModal();
    if ($("giftsModal")?.classList.contains("open")) closeGiftsModal();
  });
}

let initialized = false;
async function initApp() {
  if (initialized) return;
  initialized = true;
  bindEvents();
  await loadConfig();
  checkAppUpdate(false);

  // Мягкий автозапуск RadminVPN при старте лаунчера (если установлен и выключен)
  if (typeof window.pywebview?.api?.ensure_radmin_running === "function") {
    window.pywebview.api.ensure_radmin_running().then(applyRadminStatusToPill).catch(() => {});
  }

  const authRes = await window.pywebview.api.auth_check();
  if (!authRes.logged_in) {
    setAuthMode("login");
    showAuthOverlay(true);
    await Promise.all([loadSkins(), updateRadminPill()]);
  } else {
    await loadConfig();
    await Promise.all([
      loadSkins(),
      loadMarket(),
      syncSkyblockInventory(),
      updateRadminPill(),
      loadStats(),
      sendHeartbeatAndRefresh(),
      loadSocialTab(),
    ]);
    await loadQuests();
    await autoSyncWorldProgress(false);
  }

  setInterval(updateRadminPill, 5000);
  setInterval(() => autoSyncWorldProgress(false), 4000);
  setInterval(sendHeartbeatAndRefresh, 15000);
}

window.addEventListener("pywebviewready", initApp);
if (window.pywebview?.api) {
  initApp();
}

// --- Статистика, достижения и автосинхронизация ---
function initStatIcons() {
  const map = {
    statIconDays: "items/clock_00.png",
    statIconXp: "items/experience_bottle.png",
    statIconBlocks: "blocks/cobblestone.png",
    statIconAchievements: "items/nether_star.png",
    statIconTotal: SUNFLOWER_REL,
  };
  Object.entries(map).forEach(([id, rel]) => {
    const host = $(id);
    if (!host) return;
    host.innerHTML = `<img src="${TEX_BASE}${rel}" alt="" onerror="handleTexError(this, '${rel}', '${SUNFLOWER_FALLBACK}')" />`;
  });
}

function renderStats(stats) {
  if (!stats) return;
  const set = (id, val) => {
    const el = $(id);
    if (el) el.textContent = String(val ?? 0);
  };
  set("statEarnedDays", stats.earned_days);
  set("statEarnedXp", stats.earned_xp);
  set("statEarnedBlocks", stats.earned_blocks);
  set("statEarnedAchievements", stats.earned_achievements);
  set("statEarnedTotal", stats.total_earned);

  const achProg = $("statAchievementsProgress");
  if (achProg) {
    achProg.textContent = `${stats.claimed_achievements_count ?? 0} / ${stats.total_achievements_count ?? 0}`;
  }

  if (Array.isArray(stats.achievements)) {
    cachedAchievements = stats.achievements;
    if ($("achievementsModal")?.classList.contains("open")) {
      renderAchievementsModal();
    }
  }
}

async function loadStats() {
  const res = await callApi("get_stats");
  if (res && res.ok) {
    renderStats(res.stats);
  }
}

async function autoSyncWorldProgress(force = false) {
  if (isAutoSyncBusy || isDeliveryBusy || isQuestBusy) return null;
  if (!currentConfig.username || !currentConfig.game_dir) return null;
  if ($("authOverlay")?.classList.contains("open")) return null;
  if (typeof window.pywebview?.api?.poll_world_sync !== "function") return null;

  isAutoSyncBusy = true;
  try {
    const res = await callApi("poll_world_sync", activeWorldFolder, activePlayerUid, force);
    if (res && res.ok && res.changed) {
      if (res.balance !== undefined && res.balance !== null) {
        updateBalanceDisplays(res.balance);
      }
      if (res.stats) {
        renderStats(res.stats);
      }
      await syncSkyblockInventory();
      await loadQuests();
      if (!force && res.gained && Number(res.gained.total || 0) > 0 && res.message) {
        showToast(res.message);
      }
    }
    return res;
  } catch {
    return null;
  } finally {
    isAutoSyncBusy = false;
  }
}

async function handleSyncStats() {
  const btn = $("syncStatsBtn");
  if (btn) btn.disabled = true;
  try {
    if (!activePlayerUid) {
      await syncSkyblockInventory();
    }
    let res = null;
    if (typeof window.pywebview?.api?.poll_world_sync === "function") {
      res = await autoSyncWorldProgress(true);
    } else {
      res = await callApi("sync_stats", activeWorldFolder, activePlayerUid);
      if (res && res.ok) {
        updateBalanceDisplays(res.balance);
        renderStats(res.stats);
      }
    }
    if (res && res.ok && res.message) {
      showToast(res.message);
    } else if (res?.error && !res.auth_required) {
      showToast(res.error, true);
    }
  } finally {
    if (btn) btn.disabled = false;
  }
}

// --- Бесконечные квесты ---
function updateQuestsBadge(quests) {
  const badge = $("questsReadyBadge");
  if (!badge) return;
  const readyCount = (quests || []).filter((q) => q.can_complete).length;
  badge.textContent = String(readyCount);
  badge.classList.toggle("hidden", readyCount <= 0);
}

function renderQuestsModal() {
  const list = $("questsList");
  if (!list) return;
  list.innerHTML = "";

  if (!cachedQuests.length) {
    list.innerHTML = `<div class="hint">Квесты загружаются...</div>`;
    return;
  }

  cachedQuests.forEach((q) => {
    const diff = escapeHtml(q.difficulty);
    const diffLabel = escapeHtml(QUEST_DIFF_LABELS[q.difficulty] || q.difficulty);
    const card = document.createElement("div");
    card.className = `quest-card diff-${diff}${q.can_complete ? " ready" : ""}`;

    const rewardHtml =
      q.reward_type === "common_crate"
        ? `<div class="quest-reward crate">Обычный сундук</div>`
        : `<div class="quest-reward">${renderCoinIconHtml(true)}<span>+${q.reward_coins}</span></div>`;

    const btnText = q.reward_type === "common_crate" ? "Сдать и открыть" : "Сдать";

    card.innerHTML = `
      <div class="quest-main">
        ${renderItemIconHtml(q.item_id, q.damage || 0)}
        <div class="quest-info">
          <div class="quest-head-row">
            <span class="quest-diff diff-${diff}">${diffLabel}</span>
            <strong>${escapeHtml(q.title)}</strong>
          </div>
          <div class="hint">${escapeHtml(q.item_name)} ×${q.count}</div>
          <div class="quest-progress${q.can_complete ? " ok" : ""}">
            В инвентаре: ${q.have_count} / ${q.count}
          </div>
        </div>
      </div>
      <div class="quest-side">
        ${rewardHtml}
        <button class="btn ${q.can_complete ? "primary" : "secondary"}" data-complete-quest="1" type="button" ${
          !q.can_complete || isQuestBusy ? "disabled" : ""
        }>
          ${btnText}
        </button>
      </div>
    `;

    const btn = card.querySelector('[data-complete-quest="1"]');
    btn.onclick = () => handleCompleteQuest(q, btn);
    list.appendChild(card);
  });
}

async function loadQuests(showError = false) {
  if (!activePlayerUid && currentConfig.game_dir) {
    await syncSkyblockInventory();
  }
  const res = await callApi("get_quests", activeWorldFolder, activePlayerUid);
  if (res && res.ok) {
    cachedQuests = res.quests || [];
    updateQuestsBadge(cachedQuests);
    renderQuestsModal();
  } else if (showError && res?.error && !res.auth_required) {
    showToast(res.error, true);
  }
}

function openQuestsModal() {
  const modal = $("questsModal");
  if (!modal) return;
  renderQuestsModal();
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  loadQuests(true);
}

function closeQuestsModal() {
  if (isQuestBusy) return;
  const modal = $("questsModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}

async function handleCompleteQuest(quest, btnEl) {
  if (isQuestBusy) return;
  isQuestBusy = true;
  document.querySelectorAll('#questsList button[data-complete-quest="1"]').forEach((b) => {
    b.disabled = true;
  });
  if (btnEl) btnEl.innerHTML = `<span class="spinner"></span>`;

  try {
    if (!activePlayerUid) {
      await syncSkyblockInventory();
    }
    const res = await callApi(
      "complete_quest",
      quest.slot,
      quest.id,
      activeWorldFolder,
      activePlayerUid
    );

    if (!res || !res.ok) {
      if (!res?.auth_required) showToast(res?.error || "Не удалось сдать квест", true);
      await loadQuests();
      return;
    }

    if (res.balance !== undefined && res.balance !== null) {
      updateBalanceDisplays(res.balance);
    }
    cachedQuests = res.quests || [];
    updateQuestsBadge(cachedQuests);
    await syncSkyblockInventory();

    if (res.reward_type === "common_crate" && Array.isArray(res.drops) && res.drops.length) {
      isQuestBusy = false;
      closeQuestsModal();
      openCrateResultModal(res.crate_type || "common", res.drops);
      loadMarket();
    } else {
      showToast(res.message);
    }
  } finally {
    isQuestBusy = false;
    renderQuestsModal();
  }
}

// --- Модалка достижений ---
function renderAchievementsModal() {
  const list = $("achievementsList");
  const sub = $("achievementsModalSubtitle");
  if (!list) return;
  list.innerHTML = "";

  if (!cachedAchievements.length) {
    list.innerHTML = `<div class="hint">Список достижений пока пуст. Убедись, что воркер обновлён, и нажми «Забрать награды».</div>`;
    return;
  }

  const doneCount = cachedAchievements.filter((a) => a.claimed).length;
  if (sub) {
    sub.textContent = `Открыто ${doneCount} из ${cachedAchievements.length}. Наведи на достижение, чтобы увидеть условие выполнения (учитывается инвентарь, сундук Края и блоки на острове).`;
  }

  const sorted = [...cachedAchievements].sort((a, b) => Number(a.claimed) - Number(b.claimed));

  sorted.forEach((a) => {
    const row = document.createElement("div");
    row.className = `achievement-row${a.claimed ? " claimed" : ""}`;
    row.innerHTML = `
      <div class="achievement-info">
        <div class="achievement-title">${escapeHtml(a.title)}</div>
        <div class="achievement-status">${a.claimed ? "Получено" : "Не выполнено"}</div>
      </div>
      <div class="achievement-reward">
        ${renderCoinIconHtml(true)}
        <span>+${escapeHtml(a.reward)}</span>
      </div>
    `;
    row.addEventListener("mouseenter", (e) => showAchievementTooltip(e, a));
    row.addEventListener("mousemove", moveMcTooltip);
    row.addEventListener("mouseleave", hideMcTooltip);
    list.appendChild(row);
  });
}

function openAchievementsModal() {
  const modal = $("achievementsModal");
  if (!modal) return;
  renderAchievementsModal();
  modal.classList.add("open");
  modal.setAttribute("aria-hidden", "false");
  autoSyncWorldProgress(false);
  loadStats();
}

function closeAchievementsModal() {
  hideMcTooltip();
  const modal = $("achievementsModal");
  if (!modal) return;
  modal.classList.remove("open");
  modal.setAttribute("aria-hidden", "true");
}
