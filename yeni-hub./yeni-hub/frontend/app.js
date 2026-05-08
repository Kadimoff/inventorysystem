const API_BASE = localStorage.getItem("yeniHubApiBase") || "/api/v1/yh";
const state = {
  token: localStorage.getItem("yeniHubToken") || "",
  user: JSON.parse(localStorage.getItem("yeniHubUser") || "null"),
  page: "landing",
  composerMode: "text",
  activeConversationId: null,
  messageTimer: null,
  pendingPostAttachment: null,
  pendingMessageAttachment: null,
};

const pages = document.querySelectorAll("[data-page]");
const routeLinks = document.querySelectorAll("[data-route]");
const routeButtons = document.querySelectorAll("[data-route-button]");
const navLinks = document.querySelector("[data-nav-links]");
const menuToggle = document.querySelector("[data-menu-toggle]");
const themeToggle = document.querySelector("[data-theme-toggle]");
const navSearch = document.querySelector(".nav-search input");
const notificationButton = document.querySelector('[aria-label="Notifications"]');
const postModal = document.querySelector("[data-post-modal]");
const pageNames = new Set(Array.from(pages).map((page) => page.dataset.page));

function escapeHtml(value = "") {
  return String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
}

async function api(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = { ...(isFormData ? {} : { "Content-Type": "application/json" }), ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Token ${state.token}`;
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) throw new Error(data?.error || `Request failed: ${response.status}`);
  return data;
}

function absoluteUrl(url = "") {
  if (!url) return "";
  if (url.startsWith("http")) return url;
  if (url.startsWith("/media/") || url.startsWith("/static/")) return url;
  return `${API_BASE}${url}`;
}

async function uploadFile(file) {
  if (!requireAuth()) return null;
  const formData = new FormData();
  formData.append("file", file);
  toast(`Uploading ${file.name}...`);
  const uploaded = await api("/uploads", { method: "POST", body: formData });
  toast(`${uploaded.name} uploaded`);
  return uploaded;
}

function saveSession(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("yeniHubToken", token);
  localStorage.setItem("yeniHubUser", JSON.stringify(user));
  updateAuthUI();
}

function clearSession() {
  state.token = "";
  state.user = null;
  localStorage.removeItem("yeniHubToken");
  localStorage.removeItem("yeniHubUser");
  updateAuthUI();
}

function toast(message) {
  let node = document.querySelector(".toast");
  if (!node) {
    node = document.createElement("div");
    node.className = "toast";
    document.body.appendChild(node);
  }
  node.textContent = message;
  node.classList.add("toast-visible");
  setTimeout(() => node.classList.remove("toast-visible"), 2600);
}

function routeFromHash() {
  return window.location.hash.replace("#", "") || "landing";
}

function showPage(pageName) {
  const nextPage = pageNames.has(pageName) ? pageName : "landing";
  state.page = nextPage;
  pages.forEach((page) => page.classList.toggle("page-active", page.dataset.page === nextPage));
  routeLinks.forEach((link) => link.classList.toggle("nav-active", link.dataset.route === nextPage));
  navLinks?.classList.remove("open");
  window.scrollTo({ top: 0, behavior: "smooth" });
  renderPage(nextPage);
}

function navigate(route) {
  history.pushState(null, "", `#${route}`);
  showPage(route);
}

function requireAuth(action) {
  if (state.token) return true;
  showAuthModal(action === "register" ? "register" : "login");
  return false;
}

function updateAuthUI() {
  const ghost = document.querySelector(".nav-actions .button-ghost");
  const primary = document.querySelector(".nav-actions .button-primary");
  if (!ghost || !primary) return;
  if (state.user) {
    ghost.textContent = state.user.role === "admin" ? "Admin" : "Profile";
    ghost.dataset.routeButton = "profile";
    primary.textContent = "Logout";
    primary.dataset.routeButton = "logout";
  } else {
    ghost.textContent = "Sign in";
    ghost.dataset.routeButton = "signin";
    primary.textContent = "Join now";
    primary.dataset.routeButton = "register";
  }
}

const MEMBER_PROFILES = {
  aylin: {
    name: "Aylin Mammadova",
    title: "UX/UI Designer",
    avatar: "https://i.pravatar.cc/160?img=47",
    location: "Baku, Azerbaijan",
    about: "Early-stage startup teams üçün araşdırma, wireframe və prototip axınları qurur.",
    skills: ["Figma", "UX Research", "Prototyping"],
  },
  elvin: {
    name: "Elvin Rzayev",
    title: "Backend Developer",
    avatar: "https://i.pravatar.cc/160?img=12",
    location: "Baku, Azerbaijan",
    about: "Django, PostgreSQL və API arxitekturası ilə icma məhsullarını sürətlə prototipləşdirir.",
    skills: ["Python", "Django", "PostgreSQL"],
  },
  mina: {
    name: "Mina Farhad",
    title: "Data Scientist",
    avatar: "https://i.pravatar.cc/160?img=5",
    location: "Baku, Azerbaijan",
    about: "NLP və məlumat analitikası ilə tələbə startaplarına ölçülə bilən insight-lar hazırlayır.",
    skills: ["Python", "TensorFlow", "NLP"],
  },
  rauf: {
    name: "Rauf Hasan",
    title: "Frontend Developer",
    avatar: "https://i.pravatar.cc/160?img=15",
    location: "Baku, Azerbaijan",
    about: "React və TypeScript ilə sürətli, aydın və mobilə uyğun məhsul interfeysləri qurur.",
    skills: ["React", "TypeScript", "Next.js"],
  },
  leyla: {
    name: "Leyla Karim",
    title: "Product Manager",
    avatar: "https://i.pravatar.cc/160?img=9",
    location: "Baku, Azerbaijan",
    about: "Komanda ritmini, yol xəritəsini və istifadəçi feedback-lərini məhsul qərarlarına çevirir.",
    skills: ["Agile", "Strategiya", "Analitika"],
  },
  nihat: {
    name: "Nihat Abbasov",
    title: "DevOps Engineer",
    avatar: "https://i.pravatar.cc/160?img=60",
    location: "Baku, Azerbaijan",
    about: "Container, CI və cloud axınları ilə startup məhsullarını stabil deploy səviyyəsinə gətirir.",
    skills: ["Kubernetes", "Docker", "AWS"],
  },
};

function showAuthModal(mode = "login") {
  let modal = document.querySelector(".auth-modal");
  if (!modal) {
    modal = document.createElement("dialog");
    modal.className = "auth-modal";
    modal.innerHTML = `
      <form class="auth-form" method="dialog">
        <div class="modal-header">
          <div>
            <h2 data-auth-title>Sign in to Student Startup Community</h2>
            <p data-auth-subtitle></p>
          </div>
          <button class="icon-button" type="button" data-auth-close aria-label="Close"><i data-lucide="x"></i></button>
        </div>
        <div class="auth-grid">
          <label class="wide"><span>İstifadəçi adı</span><input name="username" required placeholder="musa_aliyev" autocomplete="username" /></label>
          <label class="wide" data-register-only><span>Ad Soyad</span><input name="name" placeholder="Musa Aliyev" autocomplete="name" /></label>
          <label class="wide" data-register-only><span>Email</span><input name="email" type="email" placeholder="musa@example.com" autocomplete="email" /></label>
          <label class="wide"><span>Şifrə</span><input name="password" type="password" required placeholder="ən azı 8 simvol" autocomplete="current-password" /></label>
        </div>
        <div class="modal-actions">
          <button class="button button-outline" type="button" data-auth-switch></button>
          <button class="button button-primary" type="submit" data-auth-submit></button>
        </div>
      </form>`;
    document.body.appendChild(modal);
    modal.querySelector("[data-auth-close]").addEventListener("click", () => modal.close());
    modal.querySelector("[data-auth-switch]").addEventListener("click", () => showAuthModal(modal.dataset.mode === "login" ? "register" : "login"));
    modal.querySelector("form").addEventListener("submit", handleAuthSubmit);
  }
  modal.dataset.mode = mode;
  modal.querySelector("[data-auth-title]").textContent = mode === "login" ? "Student Startup Community-a daxil ol" : "Hesab yarat";
  modal.querySelector("[data-auth-subtitle]").textContent = mode === "login" ? "" : "Peşəkar şəbəkəyə qoşul.";
  modal.querySelector("[data-auth-submit]").textContent = mode === "login" ? "Daxil ol" : "Qeydiyyatdan keç";
  modal.querySelector("[data-auth-switch]").textContent = mode === "login" ? "Hesab yarat" : "Hesabım var";
  modal.querySelectorAll("[data-register-only]").forEach((item) => (item.hidden = mode === "login"));
  modal.querySelectorAll("[data-login-only]").forEach((item) => (item.hidden = mode !== "login"));
  modal.showModal();
  window.lucide?.createIcons();
}

function openMemberProfile(profileKey) {
  const member = MEMBER_PROFILES[profileKey];
  if (!member) return;
  let modal = document.querySelector(".member-profile-modal");
  if (!modal) {
    modal = document.createElement("dialog");
    modal.className = "member-profile-modal";
    document.body.appendChild(modal);
  }
  modal.innerHTML = `
    <article class="member-profile-card">
      <button class="icon-button member-close" type="button" aria-label="Close"><i data-lucide="x"></i></button>
      <div class="member-profile-cover"></div>
      <img src="${escapeHtml(member.avatar)}" alt="${escapeHtml(member.name)} profile photo" />
      <span class="eyebrow"><i data-lucide="sparkles"></i> İcma üzvü</span>
      <h2>${escapeHtml(member.name)}</h2>
      <p class="member-title">${escapeHtml(member.title)} · ${escapeHtml(member.location)}</p>
      <p>${escapeHtml(member.about)}</p>
      <div class="pill-cloud">${member.skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("")}</div>
    </article>`;
  modal.querySelector(".member-close")?.addEventListener("click", () => modal.close());
  modal.showModal();
  window.lucide?.createIcons();
}

function setupMemberCards() {
  document.querySelectorAll("[data-member-profile]").forEach((card) => {
    const open = () => openMemberProfile(card.dataset.memberProfile);
    card.addEventListener("click", open);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      }
    });
  });
}

async function handleAuthSubmit(event) {
  event.preventDefault();
  const modal = event.currentTarget.closest("dialog");
  const formData = new FormData(event.currentTarget);
  const payload = Object.fromEntries(formData.entries());
  try {
    const endpoint = modal.dataset.mode === "login" ? "/auth/login" : "/auth/register";
    const data = await api(endpoint, { method: "POST", body: JSON.stringify(payload) });
    saveSession(data.token, data.user);
    modal.close();
    toast(`Welcome, ${data.user.name || data.user.username}`);
    navigate("feed");
  } catch (error) {
    toast(error.message);
  }
}

function attachRoutes() {
  routeLinks.forEach((link) => {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      navigate(link.dataset.route);
    });
  });
  routeButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const route = button.dataset.routeButton;
      if (route === "logout") {
        clearSession();
        toast("Signed out");
        navigate("landing");
      } else if (route === "signin") {
        showAuthModal("login");
      } else if (route === "register") {
        showAuthModal("register");
      } else {
        navigate(route);
      }
    });
  });
}

function setupNav() {
  menuToggle?.addEventListener("click", () => navLinks?.classList.toggle("open"));
  themeToggle?.addEventListener("click", () => {
    document.body.classList.toggle("dark");
    const icon = themeToggle.querySelector("i");
    icon?.setAttribute("data-lucide", document.body.classList.contains("dark") ? "sun" : "moon");
    window.lucide?.createIcons();
  });
  notificationButton?.addEventListener("click", renderNotifications);
  navSearch?.addEventListener("input", debounce(renderSearch, 250));
}

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

async function renderNotifications() {
  if (!requireAuth()) return;
  const items = await api("/notifications").catch((error) => (toast(error.message), []));
  let dropdown = document.querySelector(".notification-dropdown");
  if (!dropdown) {
    dropdown = document.createElement("div");
    dropdown.className = "notification-dropdown";
    document.body.appendChild(dropdown);
  }
  dropdown.innerHTML = `<strong>Notifications</strong>${items.map((item) => `<p>${escapeHtml(item.text)}</p>`).join("") || "<p>No notifications yet.</p>"}`;
  dropdown.classList.toggle("open");
}

async function renderSearch(event) {
  const value = event.target.value.trim();
  let panel = document.querySelector(".search-results");
  if (!panel) {
    panel = document.createElement("div");
    panel.className = "search-results";
    document.body.appendChild(panel);
  }
  if (!value) {
    panel.classList.remove("open");
    return;
  }
  const result = await api(`/search?q=${encodeURIComponent(value)}`).catch(() => null);
  if (!result) return;
  panel.innerHTML = `
    <strong>Search results</strong>
    ${result.users.map((user) => `<button data-route-button="network">${escapeHtml(user.name)} <span>${escapeHtml(user.title)}</span></button>`).join("")}
    ${result.jobs.map((job) => `<button data-route-button="jobs">${escapeHtml(job.role)} <span>${escapeHtml(job.company)}</span></button>`).join("")}
    ${result.communities.map((community) => `<button data-route-button="communities">${escapeHtml(community.name)} <span>${escapeHtml(community.category)}</span></button>`).join("")}
  `;
  panel.querySelectorAll("[data-route-button]").forEach((button) => button.addEventListener("click", () => navigate(button.dataset.routeButton)));
  panel.classList.add("open");
}

async function renderPage(page) {
  try {
    if (page === "feed") await renderFeed();
    if (page === "profile") await renderProfile();
    if (page === "network") await renderNetwork();
    if (page === "communities") await renderCommunities();
    if (page === "messages") await renderMessages();
    if (page === "jobs") await renderJobs();
  } catch (error) {
    toast(error.message);
  } finally {
    window.lucide?.createIcons();
  }
}

function generatedAvatar(user) {
  const label = (user?.name || user?.username || "Student Startup Community").trim();
  const initials = label
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("") || "Y";
  const palette = [
    ["#16a34a", "#166534"],
    ["#0f766e", "#14532d"],
    ["#22c55e", "#15803d"],
    ["#047857", "#064e3b"],
    ["#65a30d", "#166534"],
  ];
  const key = String(user?.id || user?.username || label);
  const index = [...key].reduce((sum, char) => sum + char.charCodeAt(0), 0) % palette.length;
  const [start, end] = palette[index];
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" viewBox="0 0 160 160"><defs><linearGradient id="g" x1="0" x2="1" y1="0" y2="1"><stop stop-color="${start}"/><stop offset="1" stop-color="${end}"/></linearGradient></defs><rect width="160" height="160" rx="80" fill="url(#g)"/><text x="50%" y="55%" dominant-baseline="middle" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="54" font-weight="800" fill="#fff">${escapeHtml(initials)}</text></svg>`;
  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

function avatar(user) {
  const url = (user?.avatar_url || "").trim();
  if (url && !url.includes("i.pravatar.cc")) return absoluteUrl(url);
  return generatedAvatar(user);
}

function coverStyleAttribute(user) {
  const url = (user?.cover_url || "").trim();
  if (!url || url.includes("images.unsplash.com")) return "";
  const safeUrl = escapeHtml(absoluteUrl(url));
  return ` style="background-image: linear-gradient(135deg, rgba(20, 83, 45, 0.9), rgba(22, 163, 74, 0.66)), url('${safeUrl}')"`;
}

async function renderFeed() {
  const data = await api("/feed");
  const suggestions = state.token ? await api("/network/suggestions").catch(() => []) : await api("/users");
  const feedColumn = document.querySelector(".feed-column");
  const leftSidebar = document.querySelector(".left-sidebar");
  const rightSidebar = document.querySelector(".right-sidebar");
  if (!feedColumn || !leftSidebar || !rightSidebar) return;

  leftSidebar.innerHTML = `
    <article class="profile-mini card">
      <div class="cover-soft"${coverStyleAttribute(state.user)}></div>
      <img src="${avatar(state.user)}" alt="Profile photo" />
      <h3>${escapeHtml(state.user?.name || "Join Student Startup Community")}</h3>
      <p>${escapeHtml(state.user?.title || "Create a profile to activate your network")}</p>
      <div class="completion"><span>Profile completion</span><strong>${state.user ? "82%" : "0%"}</strong><div class="progress"><span style="width:${state.user ? 82 : 0}%"></span></div></div>
      <button class="button button-outline" type="button" data-action="profile">${state.user ? "View profile" : "Sign in"}</button>
    </article>
    <article class="shortcut-card card">
      <button type="button" data-action="saved"><i data-lucide="bookmark"></i> Saved posts</button>
      <button type="button" data-action="communities"><i data-lucide="users-round"></i> Communities</button>
      <button type="button" data-action="events"><i data-lucide="calendar-days"></i> Events</button>
    </article>`;

  feedColumn.innerHTML = `
    <article class="composer card">
      <div class="composer-row">
        <img src="${avatar(state.user)}" alt="Current user avatar" />
        <button class="composer-input" type="button" data-action="open-composer">Start a professional update</button>
      </div>
      <div class="composer-actions">
        ${["image", "video", "poll", "article"].map((mode) => `<button type="button" data-post-mode="${mode}"><i data-lucide="${mode === "poll" ? "chart-column" : mode === "article" ? "file-text" : mode}"></i> ${mode[0].toUpperCase() + mode.slice(1)}</button>`).join("")}
      </div>
    </article>
    ${data.posts.map(postCard).join("")}`;

  rightSidebar.innerHTML = `
    <article class="card side-panel"><h3>Trending topics</h3>${data.trending.map((item) => `<a href="#" data-search-tag="${item.tag}">#${item.tag}<span>${item.count} posts</span></a>`).join("")}</article>
    <article class="card side-panel"><h3>Suggested connections</h3>${suggestions.slice(0, 3).map((user) => `<div class="person-row"><img src="${avatar(user)}" alt="${escapeHtml(user.name)} avatar" /><div><strong>${escapeHtml(user.name)}</strong><span>${escapeHtml(user.title)}</span></div><button class="button button-outline" type="button" data-connect="${user.id}">Connect</button></div>`).join("")}</article>
    <article class="card side-panel"><h3>Upcoming events</h3>${data.events.map((event) => `<div class="event-row"><strong>${escapeHtml(event.title)}</strong><span>${escapeHtml(event.time)}</span></div>`).join("")}</article>`;

  bindFeedActions();
}

function postCard(post) {
  const admin = state.user?.role === "admin" ? `<button class="button button-ghost" type="button" data-admin-delete-post="${post.id}">Delete</button>` : "";
  const media = post.media_url
    ? post.post_type === "image"
      ? `<div class="image-card"><img src="${escapeHtml(absoluteUrl(post.media_url))}" alt="Post media" /></div>`
      : `<a class="attachment-card" href="${escapeHtml(absoluteUrl(post.media_url))}" target="_blank" rel="noopener"><i data-lucide="paperclip"></i><span>${escapeHtml(post.preview_title || "Attached file")}</span><small>${escapeHtml(post.preview_subtitle || "Open attachment")}</small></a>`
    : "";
  const preview = post.preview_title ? `<div class="post-preview"><span class="tag">${escapeHtml(post.post_type)}</span><strong>${escapeHtml(post.preview_title)}</strong><small>${escapeHtml(post.preview_subtitle)}</small></div>` : "";
  return `
    <article class="post-card card" data-post-id="${post.id}">
      <div class="post-header">
        <img src="${avatar(post.author)}" alt="${escapeHtml(post.author?.name || "User")} avatar" />
        <div><strong>${escapeHtml(post.author?.name || "Student Startup Community member")}</strong><span>${escapeHtml(post.author?.title || "Professional")} · ${new Date(post.created_at).toLocaleString()}</span></div>
        <div class="post-menu">${admin}<button class="icon-button" type="button" aria-label="Post menu"><i data-lucide="more-horizontal"></i></button></div>
      </div>
      <p>${escapeHtml(post.content)}</p>
      ${media}${preview}
      <div class="engagement"><span>${post.reaction_count} reactions</span><span>${post.comment_count} comments · ${post.repost_count} reposts</span></div>
      <div class="post-actions">
        <button type="button" data-like="${post.id}"><i data-lucide="thumbs-up"></i> ${post.liked ? "Liked" : "Like"}</button>
        <button type="button" data-comment="${post.id}"><i data-lucide="message-circle"></i> Comment</button>
        <button type="button" data-repost="${post.id}"><i data-lucide="repeat-2"></i> Repost</button>
        <button type="button" data-message-author="${post.author?.id || ""}"><i data-lucide="send"></i> Message</button>
        <button type="button" data-save-post="${post.id}"><i data-lucide="bookmark"></i> ${post.saved ? "Saved" : "Save"}</button>
      </div>
    </article>`;
}

function bindFeedActions() {
  document.querySelectorAll("[data-action='open-composer']").forEach((button) => button.addEventListener("click", openComposer));
  document.querySelectorAll("[data-post-mode]").forEach((button) =>
    button.addEventListener("click", () => {
      state.composerMode = button.dataset.postMode;
      openComposer();
    })
  );
  document.querySelectorAll("[data-like]").forEach((button) => button.addEventListener("click", () => authAction(`/posts/${button.dataset.like}/like`, { method: "POST" }, renderFeed)));
  document.querySelectorAll("[data-save-post]").forEach((button) => button.addEventListener("click", () => authAction(`/posts/${button.dataset.savePost}/save`, { method: "POST" }, () => toast("Post saved"))));
  document.querySelectorAll("[data-repost]").forEach((button) => button.addEventListener("click", () => authAction(`/posts/${button.dataset.repost}/repost`, { method: "POST", body: JSON.stringify({}) }, renderFeed)));
  document.querySelectorAll("[data-comment]").forEach((button) =>
    button.addEventListener("click", async () => {
      if (!requireAuth()) return;
      const text = prompt("Write a comment");
      if (text) await authAction(`/posts/${button.dataset.comment}/comments`, { method: "POST", body: JSON.stringify({ text }) }, renderFeed);
    })
  );
  document.querySelectorAll("[data-connect]").forEach((button) => button.addEventListener("click", () => authAction("/connections", { method: "POST", body: JSON.stringify({ user_id: button.dataset.connect }) }, () => (button.textContent = "Connected"))));
  document.querySelectorAll("[data-admin-delete-post]").forEach((button) => button.addEventListener("click", () => authAction(`/admin/posts/${button.dataset.adminDeletePost}`, { method: "DELETE" }, renderFeed)));
  document.querySelectorAll("[data-message-author]").forEach((button) =>
    button.addEventListener("click", async () => {
      if (!requireAuth()) return;
      const userId = button.dataset.messageAuthor;
      if (!userId || Number(userId) === state.user.id) return navigate("messages");
      const conversation = await api("/conversations", { method: "POST", body: JSON.stringify({ user_id: userId }) });
      state.activeConversationId = conversation.id;
      navigate("messages");
    })
  );
  document.querySelector("[data-action='profile']")?.addEventListener("click", () => (state.user ? navigate("profile") : showAuthModal("login")));
  document.querySelector("[data-action='saved']")?.addEventListener("click", renderSavedPosts);
  document.querySelector("[data-action='events']")?.addEventListener("click", renderEventsPanel);
  document.querySelector("[data-action='communities']")?.addEventListener("click", () => navigate("communities"));
}

async function renderSavedPosts() {
  if (!requireAuth()) return;
  const posts = await api("/posts/saved");
  const feedColumn = document.querySelector(".feed-column");
  if (!feedColumn) return;
  feedColumn.innerHTML = `
    <article class="card profile-section">
      <h2>Saved posts</h2>
      <p>Your saved opportunities, discussions and professional updates stay here.</p>
      <button class="button button-outline" type="button" data-action="back-feed">Back to feed</button>
    </article>
    ${posts.length ? posts.map(postCard).join("") : `<article class="card profile-section"><h2>No saved posts yet</h2><p>Save posts from the feed to build your reading list.</p></article>`}`;
  document.querySelector("[data-action='back-feed']")?.addEventListener("click", renderFeed);
  bindFeedActions();
  window.lucide?.createIcons();
}

async function renderEventsPanel() {
  const events = await api("/events");
  const feedColumn = document.querySelector(".feed-column");
  if (!feedColumn) return;
  feedColumn.innerHTML = `
    <article class="card profile-section">
      <h2>Upcoming events</h2>
      <p>Community-led salons, reviews and demo sessions for professional growth.</p>
      <button class="button button-outline" type="button" data-action="back-feed">Back to feed</button>
    </article>
    ${events.map((event) => `<article class="card event-card"><span class="tag">${escapeHtml(event.category)}</span><h3>${escapeHtml(event.title)}</h3><p>${escapeHtml(event.time)} · ${event.attendees} attendees</p><button class="button button-primary" type="button" data-event-rsvp="${event.id}">RSVP</button></article>`).join("")}`;
  document.querySelector("[data-action='back-feed']")?.addEventListener("click", renderFeed);
  document.querySelectorAll("[data-event-rsvp]").forEach((button) => button.addEventListener("click", () => {
    button.textContent = "RSVP confirmed";
    toast("Event added to your calendar shortlist");
  }));
  window.lucide?.createIcons();
}

async function authAction(path, options, after) {
  if (!requireAuth()) return;
  try {
    await api(path, options);
    after?.();
  } catch (error) {
    toast(error.message);
  }
}

function openComposer() {
  if (!requireAuth()) return;
  postModal?.showModal();
  const textarea = postModal?.querySelector("textarea");
  if (textarea) textarea.placeholder = `Create a ${state.composerMode} post...`;
  renderPostAttachmentPreview();
}

function bindPostModal() {
  if (!postModal) return;
  postModal.querySelector("[data-close-modal]")?.addEventListener("click", () => postModal.close());
  postModal.querySelector(".button-outline")?.addEventListener("click", () => {
    if (!requireAuth()) return;
    getPostFileInput().click();
  });
  postModal.querySelector("form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!requireAuth()) return;
    const textarea = postModal.querySelector("textarea");
    const content = textarea.value.trim();
    if (!content) return toast("Post content is required");
    await api("/posts", {
      method: "POST",
      body: JSON.stringify({
        content,
        post_type: state.pendingPostAttachment?.mime?.startsWith("image/") ? "image" : state.composerMode,
        media_url: state.pendingPostAttachment?.url || "",
        preview_title: state.pendingPostAttachment?.name || (state.composerMode === "article" ? "Professional update" : ""),
        preview_subtitle: state.pendingPostAttachment ? `${state.pendingPostAttachment.mime || "file"} · ${formatBytes(state.pendingPostAttachment.size || 0)}` : (state.composerMode === "article" ? "Published from Student Startup Community" : ""),
      }),
    });
    textarea.value = "";
    postModal.close();
    state.composerMode = "text";
    state.pendingPostAttachment = null;
    renderPostAttachmentPreview();
    await renderFeed();
  });
}

function getPostFileInput() {
  let input = document.querySelector("[data-post-file-input]");
  if (!input) {
    input = document.createElement("input");
    input.type = "file";
    input.hidden = true;
    input.dataset.postFileInput = "true";
    input.accept = ".pdf,.png,.jpg,.jpeg,.gif,.webp,.txt,.md,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.zip,.mp4,.mov";
    document.body.appendChild(input);
    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      input.value = "";
      if (!file) return;
      state.pendingPostAttachment = await uploadFile(file);
      state.composerMode = state.pendingPostAttachment?.mime?.startsWith("image/") ? "image" : "file";
      renderPostAttachmentPreview();
    });
  }
  return input;
}

function renderPostAttachmentPreview() {
  if (!postModal) return;
  let preview = postModal.querySelector(".attachment-preview");
  if (!preview) {
    preview = document.createElement("div");
    preview.className = "attachment-preview";
    postModal.querySelector("textarea")?.insertAdjacentElement("afterend", preview);
  }
  if (!state.pendingPostAttachment) {
    preview.hidden = true;
    preview.innerHTML = "";
    return;
  }
  preview.hidden = false;
  preview.innerHTML = `<i data-lucide="paperclip"></i><div><strong>${escapeHtml(state.pendingPostAttachment.name)}</strong><span>${escapeHtml(state.pendingPostAttachment.mime || "file")} · ${formatBytes(state.pendingPostAttachment.size || 0)}</span></div><button type="button" class="icon-button" data-clear-post-file><i data-lucide="x"></i></button>`;
  preview.querySelector("[data-clear-post-file]")?.addEventListener("click", () => {
    state.pendingPostAttachment = null;
    renderPostAttachmentPreview();
  });
  window.lucide?.createIcons();
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

async function renderProfile() {
  if (!requireAuth()) return;
  const [{ user }, myPosts, savedPosts, communities, jobs, adminOverview, adminBackups] = await Promise.all([
    api("/auth/me"),
    api("/users/me/posts").catch(() => []),
    api("/posts/saved").catch(() => []),
    api("/communities").catch(() => []),
    api("/jobs").catch(() => []),
    state.user?.role === "admin" ? api("/admin/overview").catch(() => null) : Promise.resolve(null),
    state.user?.role === "admin" ? api("/admin/backups").catch(() => []) : Promise.resolve([]),
  ]);
  state.user = user;
  localStorage.setItem("yeniHubUser", JSON.stringify(user));
  const layout = document.querySelector(".profile-layout");
  if (!layout) return;
  const skills = (user.skills || "").split(",").filter(Boolean).map((skill) => skill.trim());
  const joinedCommunities = communities.filter((community) => community.joined).slice(0, 4);
  const featuredJobs = jobs.slice(0, 3);
  const adminPanel = adminOverview
    ? `<section class="card profile-section admin-overview"><h2>Admin overview</h2><div class="metric-grid">
        <div><strong>${adminOverview.users}</strong><span>Total users</span></div>
        <div><strong>${adminOverview.posts}</strong><span>Live posts</span></div>
        <div><strong>${adminOverview.communities}</strong><span>Communities</span></div>
        <div><strong>${adminOverview.applications}</strong><span>Applications</span></div>
        <div><strong>${adminBackups.length}</strong><span>Backups</span></div>
      </div><p>Moderation tools are enabled across posts, communities, jobs, user status and runtime backups.</p><button class="button button-outline" type="button" data-admin-create-backup><i data-lucide="database-backup"></i> Create backup</button></section>`
    : "";
  layout.innerHTML = `
    <article class="profile-hero card">
      <div class="profile-cover"${coverStyleAttribute(user)}></div>
      <div class="profile-main">
        <img class="profile-avatar" src="${avatar(user)}" alt="${escapeHtml(user.name)} profile photo" />
        <div><h1>${escapeHtml(user.name)}</h1><p>${escapeHtml(user.about)}</p><span><i data-lucide="map-pin"></i> ${escapeHtml(user.location)} · ${user.connection_count} connections · ${user.post_count} posts</span></div>
        <div class="profile-actions"><button class="button button-primary" type="button" data-action="edit-profile"><i data-lucide="pencil"></i> Edit</button><button class="button button-outline" type="button" data-route-button="messages"><i data-lucide="message-square"></i> Messages</button><button class="button button-ghost" type="button">${escapeHtml(user.role)}</button></div>
      </div>
    </article>
    <div class="tab-bar card">${["About", "Experience", "Skills", "Activity", "Projects"].map((tab, index) => `<button class="${index === 0 ? "tab-active" : ""}" type="button" data-profile-tab="${tab.toLowerCase()}">${tab}</button>`).join("")}</div>
    <div class="profile-content">
      ${adminPanel}
      <section class="card profile-section" data-tab-panel="about"><h2>About</h2><p>${escapeHtml(user.about || "No bio yet.")}</p><div class="profile-facts"><span>${escapeHtml(user.email)}</span><span>${escapeHtml(user.website || "No website yet")}</span><span>${escapeHtml(user.availability)}</span></div></section>
      <section class="card profile-section" data-tab-panel="experience"><h2>Experience</h2><div class="experience-card"><i data-lucide="building-2"></i><div><strong>${escapeHtml(user.title)} · ${escapeHtml(user.company)}</strong><span>${escapeHtml(user.location)}</span><p>${escapeHtml(user.industry)} professional focused on ${escapeHtml(user.skills)}.</p></div></div><div class="experience-card"><i data-lucide="shield-check"></i><div><strong>Community contribution</strong><span>${joinedCommunities.length || communities.length} relevant communities</span><p>Participates in focused professional communities and opportunity discovery.</p></div></div></section>
      <section class="card profile-section" data-tab-panel="skills"><h2>Skills</h2><div class="pill-cloud">${skills.map((skill) => `<span>${escapeHtml(skill)}</span>`).join("") || "<span>Profile building</span>"}</div></section>
      <section class="card profile-section" data-tab-panel="activity"><h2>Activity</h2>${myPosts.slice(0, 3).map((post) => `<article class="mini-activity"><strong>${escapeHtml(post.preview_title || post.post_type)}</strong><p>${escapeHtml(post.content)}</p><span>${post.reaction_count} reactions · ${post.comment_count} comments</span></article>`).join("") || `<p>No recent posts yet.</p>`}</section>
      <section class="card profile-section" data-tab-panel="projects"><h2>Projects</h2><div class="project-grid"><article><strong>Trust Profile Score</strong><p>Profile completeness and reputation surface for professional networks.</p></article><article><strong>Opportunity Marketplace</strong><p>Saved ${savedPosts.length} posts and tracking ${featuredJobs.length} active opportunities.</p></article></div></section>
      <section class="card profile-section"><h2>Communities</h2><div class="pill-cloud">${(joinedCommunities.length ? joinedCommunities : communities.slice(0, 4)).map((community) => `<span>${escapeHtml(community.name)}</span>`).join("")}</div></section>
      <section class="card profile-section"><h2>Recommended opportunities</h2>${featuredJobs.map((job) => `<article class="mini-activity"><strong>${escapeHtml(job.role)}</strong><p>${escapeHtml(job.company)} · ${escapeHtml(job.location)}</p><span>${escapeHtml(job.skills)}</span></article>`).join("")}</section>
    </div>`;
  layout.querySelectorAll("[data-route-button]").forEach((button) => button.addEventListener("click", () => navigate(button.dataset.routeButton)));
  layout.querySelector("[data-admin-create-backup]")?.addEventListener("click", async () => {
    await authAction("/admin/backups", { method: "POST", body: JSON.stringify({ reason: "admin-ui" }) }, () => toast("Backup created"));
    await renderProfile();
  });
  layout.querySelector("[data-action='edit-profile']")?.addEventListener("click", editProfile);
  layout.querySelectorAll("[data-profile-tab]").forEach((button) => button.addEventListener("click", () => {
    layout.querySelectorAll("[data-profile-tab]").forEach((item) => item.classList.remove("tab-active"));
    button.classList.add("tab-active");
    const panel = layout.querySelector(`[data-tab-panel="${button.dataset.profileTab}"]`);
    panel?.scrollIntoView({ behavior: "smooth", block: "center" });
  }));
}

async function editProfile() {
  if (!requireAuth()) return;
  const title = prompt("Update title", state.user.title || "");
  if (title === null) return;
  const about = prompt("Update about", state.user.about || "");
  if (about === null) return;
  const data = await api("/users/me", { method: "PATCH", body: JSON.stringify({ title, about }) });
  state.user = data.user;
  localStorage.setItem("yeniHubUser", JSON.stringify(data.user));
  toast("Profile updated");
  await renderProfile();
}

async function renderNetwork() {
  const users = await api("/users");
  const grid = document.querySelector(".people-grid");
  const filterRow = document.querySelector("#network .filter-row");
  if (!grid || !filterRow) return;
  const render = (items) => {
    grid.innerHTML = items.map((user) => `<article class="person-card card"><img src="${avatar(user)}" alt="${escapeHtml(user.name)} avatar" /><h3>${escapeHtml(user.name)}</h3><p>${escapeHtml(user.title)}</p><span>Mutual interests: ${escapeHtml(user.industry)}, ${escapeHtml(user.availability)}</span><div class="pill-cloud">${(user.skills || "").split(",").slice(0, 3).map((skill) => `<span>${escapeHtml(skill.trim())}</span>`).join("")}</div><button class="button button-primary" type="button" data-connect="${user.id}">Connect</button></article>`).join("");
    grid.querySelectorAll("[data-connect]").forEach((button) => button.addEventListener("click", () => authAction("/connections", { method: "POST", body: JSON.stringify({ user_id: button.dataset.connect }) }, () => (button.textContent = "Connected"))));
  };
  render(users);
  filterRow.onchange = filterRow.oninput = debounce(async () => {
    const q = filterRow.querySelector("input").value;
    const selects = filterRow.querySelectorAll("select");
    const params = new URLSearchParams({ q, industry: selects[0].value === "Industry" ? "" : selects[0].value, location: selects[1].value === "Location" ? "" : selects[1].value, skill: selects[2].value === "Skill" ? "" : selects[2].value, availability: selects[3].value === "Availability" ? "" : selects[3].value });
    render(await api(`/users?${params}`));
  }, 250);
}

async function renderCommunities() {
  const [communities, discussions] = await Promise.all([api("/communities"), api("/communities/1/discussions").catch(() => [])]);
  const grid = document.querySelector(".community-grid");
  const panel = document.querySelector(".discussion-panel");
  if (!grid) return;
  grid.innerHTML = communities.map((community) => `<article class="community-card card"><span>${escapeHtml(community.category)}</span><h3>${escapeHtml(community.name)}</h3><p>${escapeHtml(community.description)}</p><small>${community.member_count.toLocaleString()} members · ${escapeHtml(community.activity_preview)}</small><button class="button button-primary" data-join-community="${community.id}" data-joined="${community.joined}">${community.joined ? "Joined" : "Join"}</button>${state.user?.role === "admin" ? `<button class="button button-ghost" data-admin-delete-community="${community.id}">Delete</button>` : ""}</article>`).join("");
  if (panel) panel.innerHTML = `<h2>Featured discussions</h2>${discussions.map((item) => `<article><strong>${escapeHtml(item.title)}</strong><span>${item.reply_count} replies</span></article>`).join("")}`;
  grid.querySelectorAll("[data-join-community]").forEach((button) => button.addEventListener("click", () => authAction(`/communities/${button.dataset.joinCommunity}/join`, { method: "POST", body: JSON.stringify({ join: button.dataset.joined !== "true" }) }, renderCommunities)));
  grid.querySelectorAll("[data-admin-delete-community]").forEach((button) => button.addEventListener("click", () => authAction(`/admin/communities/${button.dataset.adminDeleteCommunity}`, { method: "DELETE" }, renderCommunities)));
}

async function renderMessages() {
  if (!requireAuth()) return;
  const conversations = await api("/conversations");
  const shell = document.querySelector(".messaging-shell");
  if (!shell) return;
  const hasActiveConversation = conversations.some((item) => item.id === state.activeConversationId);
  state.activeConversationId = hasActiveConversation ? state.activeConversationId : conversations[0]?.id;
  shell.innerHTML = `<aside class="conversation-list"><h2>Messages</h2>${conversations.map((item) => `<div class="chat-item ${item.id === state.activeConversationId ? "chat-active" : ""}" data-conversation="${item.id}"><img src="${avatar(item.other_user)}" alt="${escapeHtml(item.other_user.name)} avatar" /><div><strong>${escapeHtml(item.other_user.name)}</strong><span>${escapeHtml(item.last_message?.attachment_name || item.last_message?.text || "No messages yet")}</span></div></div>`).join("")}</aside><section class="chat-panel"><div class="chat-header"><div><strong data-chat-title>Conversation</strong><span><i></i> Online now</span></div><button class="icon-button" type="button"><i data-lucide="phone"></i></button></div><div class="chat-body"></div><div class="message-attachment-preview" hidden></div><div class="chat-compose"><button class="icon-button" type="button" data-attach-message aria-label="Attach file"><i data-lucide="paperclip"></i></button><input type="text" placeholder="Write a professional message" /><button class="icon-button" type="button" data-emoji-message aria-label="Add emoji"><i data-lucide="smile"></i></button><button class="button button-primary" type="button" data-send-message><i data-lucide="send"></i> Send</button></div></section>`;
  shell.querySelectorAll("[data-conversation]").forEach((item) => item.addEventListener("click", () => {
    state.activeConversationId = Number(item.dataset.conversation);
    renderMessages();
  }));
  shell.querySelector("[data-send-message]")?.addEventListener("click", sendMessage);
  shell.querySelector("[data-attach-message]")?.addEventListener("click", () => getMessageFileInput().click());
  shell.querySelector("[data-emoji-message]")?.addEventListener("click", () => {
    const input = document.querySelector(".chat-compose input");
    if (input) input.value = `${input.value} 🙂`.trim();
    input?.focus();
  });
  shell.querySelector(".chat-compose input")?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });
  await renderActiveConversation();
  renderMessageAttachmentPreview();
  clearInterval(state.messageTimer);
  state.messageTimer = setInterval(renderActiveConversation, 5000);
}

async function renderActiveConversation() {
  if (!state.activeConversationId || state.page !== "messages") return;
  const messages = await api(`/conversations/${state.activeConversationId}/messages`).catch(() => []);
  const body = document.querySelector(".chat-body");
  const title = document.querySelector("[data-chat-title]");
  if (!body) return;
  const other = messages.find((message) => message.sender_id !== state.user.id)?.sender;
  if (title && other) title.textContent = other.name;
  body.innerHTML = messages.map((message) => `<div class="bubble ${message.sender_id === state.user.id ? "bubble-out" : "bubble-in"}"><span>${escapeHtml(message.text)}</span>${message.attachment_url ? `<a class="message-file" href="${escapeHtml(absoluteUrl(message.attachment_url))}" target="_blank" rel="noopener"><i data-lucide="paperclip"></i>${escapeHtml(message.attachment_name || "Attachment")}</a>` : ""}</div>`).join("");
  window.lucide?.createIcons();
}

async function sendMessage() {
  const input = document.querySelector(".chat-compose input");
  const text = input?.value.trim();
  if ((!text && !state.pendingMessageAttachment) || !state.activeConversationId) return;
  await api(`/conversations/${state.activeConversationId}/messages`, {
    method: "POST",
    body: JSON.stringify({
      text,
      attachment_url: state.pendingMessageAttachment?.url || "",
      attachment_name: state.pendingMessageAttachment?.name || "",
      attachment_mime: state.pendingMessageAttachment?.mime || "",
    }),
  });
  input.value = "";
  state.pendingMessageAttachment = null;
  renderMessageAttachmentPreview();
  await renderActiveConversation();
}

function getMessageFileInput() {
  let input = document.querySelector("[data-message-file-input]");
  if (!input) {
    input = document.createElement("input");
    input.type = "file";
    input.hidden = true;
    input.dataset.messageFileInput = "true";
    input.accept = ".pdf,.png,.jpg,.jpeg,.gif,.webp,.txt,.md,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.zip,.mp4,.mov";
    document.body.appendChild(input);
    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      input.value = "";
      if (!file) return;
      state.pendingMessageAttachment = await uploadFile(file);
      renderMessageAttachmentPreview();
    });
  }
  return input;
}

function renderMessageAttachmentPreview() {
  const preview = document.querySelector(".message-attachment-preview");
  if (!preview) return;
  if (!state.pendingMessageAttachment) {
    preview.hidden = true;
    preview.innerHTML = "";
    return;
  }
  preview.hidden = false;
  preview.innerHTML = `<i data-lucide="paperclip"></i><div><strong>${escapeHtml(state.pendingMessageAttachment.name)}</strong><span>${escapeHtml(state.pendingMessageAttachment.mime || "file")} · ${formatBytes(state.pendingMessageAttachment.size || 0)}</span></div><button type="button" class="icon-button" data-clear-message-file><i data-lucide="x"></i></button>`;
  preview.querySelector("[data-clear-message-file]")?.addEventListener("click", () => {
    state.pendingMessageAttachment = null;
    renderMessageAttachmentPreview();
  });
  window.lucide?.createIcons();
}

async function renderJobs() {
  const results = document.querySelector(".job-results");
  const filters = document.querySelector(".job-filters");
  if (!results || !filters) return;
  const load = async () => {
    const role = filters.querySelector("input").value;
    const selects = filters.querySelectorAll("select");
    const params = new URLSearchParams({ role, location: selects[0].value, type: selects[1].value });
    const jobs = await api(`/jobs?${params}`);
    results.innerHTML = `<div class="page-heading"><span class="eyebrow">Opportunities</span><h1>Find roles, projects, and teammates.</h1>${state.user?.role === "admin" ? `<button class="button button-primary" type="button" data-admin-create-job><i data-lucide="plus"></i> Add job</button>` : ""}</div>${jobs.map((job) => `<article class="job-card card"><div><span class="tag">${job.featured ? "Featured" : job.job_type}</span><h3>${escapeHtml(job.role)}</h3><p>${escapeHtml(job.company)} · ${escapeHtml(job.location)} · ${escapeHtml(job.job_type)}</p></div><div class="pill-cloud">${(job.skills || "").split(",").map((skill) => `<span>${escapeHtml(skill.trim())}</span>`).join("")}</div><div class="job-actions"><button class="button button-primary" data-apply-job="${job.id}">${job.applied ? "Applied" : "Easy apply"}</button><button class="button button-outline" data-save-job="${job.id}"><i data-lucide="bookmark"></i> ${job.saved ? "Saved" : "Save"}</button>${state.user?.role === "admin" ? `<button class="button button-ghost" data-admin-hide-job="${job.id}">Hide</button>` : ""}</div></article>`).join("")}`;
    results.querySelectorAll("[data-apply-job]").forEach((button) => button.addEventListener("click", () => authAction(`/jobs/${button.dataset.applyJob}/apply`, { method: "POST" }, () => (button.textContent = "Applied"))));
    results.querySelectorAll("[data-save-job]").forEach((button) => button.addEventListener("click", () => authAction(`/jobs/${button.dataset.saveJob}/save`, { method: "POST" }, () => (button.innerHTML = '<i data-lucide="bookmark"></i> Saved'))));
    results.querySelector("[data-admin-create-job]")?.addEventListener("click", createAdminJob);
    results.querySelectorAll("[data-admin-hide-job]").forEach((button) => button.addEventListener("click", () => authAction(`/admin/jobs/${button.dataset.adminHideJob}`, { method: "PATCH", body: JSON.stringify({ hidden: true }) }, load)));
    window.lucide?.createIcons();
  };
  filters.querySelector("button")?.addEventListener("click", load);
  await load();
}

async function createAdminJob() {
  const role = prompt("Role title", "Community Program Manager");
  if (!role) return;
  const company = prompt("Company", "Student Startup Community");
  if (!company) return;
  await authAction("/admin/jobs", {
    method: "POST",
    body: JSON.stringify({
      role,
      company,
      location: "Remote",
      job_type: "Full-time",
      skills: "Community, Operations, Growth",
      description: "Created from the admin quick action.",
      featured: true,
    }),
  }, renderJobs);
}

window.addEventListener("popstate", () => showPage(routeFromHash()));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") navLinks?.classList.remove("open");
});

window.addEventListener("DOMContentLoaded", async () => {
  attachRoutes();
  setupMemberCards();
  setupNav();
  bindPostModal();
  updateAuthUI();
  if (state.token) {
    try {
      const { user } = await api("/auth/me");
      state.user = user;
      localStorage.setItem("yeniHubUser", JSON.stringify(user));
      updateAuthUI();
    } catch (_error) {
      clearSession();
    }
  }
  showPage(routeFromHash());
  window.lucide?.createIcons();
});
