"use strict";
try {
    const savedTheme = localStorage.getItem("churnguard-theme");
    if (savedTheme === "dark" || savedTheme === "light") document.documentElement.dataset.theme = savedTheme;
} catch (error) {}
document.getElementById("theme-toggle")?.addEventListener("click", () => {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("churnguard-theme", theme); } catch (error) {}
});
const page = document.getElementById("account-page");
let csrfToken = null;
let historyOffset = 0;
const pageSize = 25;

async function getCsrf() {
    if (!csrfToken) {
        const response = await fetch("/auth/csrf");
        if (response.status === 401) { location.assign("/login"); throw new Error("Please sign in."); }
        if (!response.ok) throw new Error("Could not prepare this secure request.");
        csrfToken = (await response.json()).csrf_token;
    }
    return csrfToken;
}

async function secureFetch(url, options = {}) {
    const headers = new Headers(options.headers || {});
    if (options.method && options.method !== "GET") headers.set("X-CSRF-Token", await getCsrf());
    const response = await fetch(url, { ...options, headers });
    if (response.status === 401) { location.assign("/login"); throw new Error("Please sign in."); }
    return response;
}

async function signOut() {
    try { await secureFetch("/auth/logout", { method: "POST" }); }
    finally { location.assign("/"); }
}
document.getElementById("logout-button").addEventListener("click", signOut);

function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

async function loadProfile() {
    const response = await fetch("/auth/me");
    if (response.status === 401) { location.assign("/login"); return; }
    const user = await response.json();
    document.getElementById("profile-email").textContent = user.email;
    const created = document.getElementById("profile-created");
    created.dateTime = user.created_at;
    created.textContent = new Date(user.created_at).toLocaleString();
    document.getElementById("profile-view").hidden = false;
}

async function loadHistory() {
    const status = document.getElementById("history-message");
    const list = document.getElementById("history-list");
    status.textContent = "Loading history…";
    list.replaceChildren();
    try {
        const response = await fetch(`/auth/history?limit=${pageSize}&offset=${historyOffset}`);
        if (response.status === 401) { location.assign("/login"); return; }
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "History could not be loaded.");
        data.items.forEach((run) => {
            const card = el("article", "history-run");
            const header = el("header");
            const title = el("strong", "", `${run.prediction_type} · ${run.row_count} customer${run.row_count === 1 ? "" : "s"}`);
            const date = el("time", "", new Date(run.created_at).toLocaleString());
            date.dateTime = run.created_at;
            header.append(title, date);
            const remove = el("button", "text-button", "Delete record");
            remove.type = "button";
            remove.addEventListener("click", async () => {
                try {
                    const result = await secureFetch(`/auth/history/${encodeURIComponent(run.id)}`, { method: "DELETE" });
                    if (!result.ok) throw new Error("History record could not be deleted.");
                    await loadHistory();
                } catch (error) { status.textContent = error.message; }
            });
            card.append(header);
            run.results.slice(0, 10).forEach((item) => {
                const line = el("p", "", `${item.prediction} · ${(item.churn_probability * 100).toFixed(2)}% · ${item.risk_level} risk`);
                card.append(line);
            });
            const open = el("a", "text-button", "Open analysis");
            open.href = `/dashboard?analysis=${encodeURIComponent(run.id)}`;
            card.append(open);
            card.append(remove);
            list.append(card);
        });
        status.textContent = data.items.length ? "" : "No prediction history yet.";
        document.getElementById("history-page").textContent = `Showing ${historyOffset + 1}–${historyOffset + data.items.length}`;
        document.getElementById("history-previous").disabled = historyOffset === 0;
        document.getElementById("history-next").disabled = data.items.length < pageSize;
    } catch (error) { status.textContent = error.message; }
}

if (page.dataset.view === "history") {
    document.getElementById("history-view").hidden = false;
    document.getElementById("history-previous").addEventListener("click", () => { historyOffset = Math.max(0, historyOffset - pageSize); loadHistory(); });
    document.getElementById("history-next").addEventListener("click", () => { historyOffset += pageSize; loadHistory(); });
    loadHistory();
} else {
    loadProfile().catch(() => {});
}
