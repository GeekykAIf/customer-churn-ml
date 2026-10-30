"use strict";

const themeToggle = document.getElementById("theme-toggle");
function applyAuthTheme(theme) {
    document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
    try { localStorage.setItem("churnguard-theme", document.documentElement.dataset.theme); } catch (error) {}
}
try {
    const savedTheme = localStorage.getItem("churnguard-theme");
    if (savedTheme === "dark" || savedTheme === "light") document.documentElement.dataset.theme = savedTheme;
} catch (error) {}
themeToggle?.addEventListener("click", () => applyAuthTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

const page = document.getElementById("auth-page");
const mode = location.pathname;
const form = document.getElementById("auth-form");
const message = document.getElementById("auth-message");
const submit = document.getElementById("auth-submit");
const emailField = document.getElementById("email-field");
const passwordField = document.getElementById("password-field");
const newPasswordField = document.getElementById("new-password-field");
const password = document.getElementById("password");
const newPassword = document.getElementById("new-password");
const confirmPassword = document.getElementById("confirm-password");
const confirmPasswordField = document.getElementById("confirm-password-field");
const primaryLink = document.getElementById("auth-link-primary");
const secondaryLink = document.getElementById("auth-link-secondary");
const backLink = document.getElementById("auth-link-back");
const resetToken = new URLSearchParams(location.hash.slice(1)).get("token") || "";
if (location.hash) history.replaceState(null, "", location.pathname + location.search);
const apiBaseUrl = document.querySelector('meta[name="api-base-url"]')?.content;
function resolveApiBaseUrl(configuredBase) {
    const originValue = window.location.origin;
    const currentOrigin = originValue && originValue !== "null"
        ? new URL(originValue).origin
        : new URL(window.location.href).origin;
    const candidate = typeof configuredBase === "string" ? configuredBase.trim().replace(/\/+$/, "") : "";
    if (!candidate || /^(null|undefined|none)$/i.test(candidate) || candidate === "__BACKEND_URL__") {
        return currentOrigin;
    }
    try {
        const parsed = new URL(candidate);
        if (["http:", "https:"].includes(parsed.protocol)
            && parsed.hostname && !parsed.username && !parsed.password
            && parsed.pathname === "/" && !parsed.search && !parsed.hash) {
            return parsed.origin;
        }
    } catch (error) {}
    return currentOrigin;
}
const resolvedApiBaseUrl = resolveApiBaseUrl(apiBaseUrl);
function apiUrl(path) {
    const relativePath = String(path).replace(/^\/+/, "");
    return new URL(relativePath, `${resolvedApiBaseUrl}/`).toString();
}

document.querySelectorAll("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
        const input = document.getElementById(button.dataset.togglePassword);
        if (!input) return;
        const visible = input.type === "password";
        input.type = visible ? "text" : "password";
        button.textContent = visible ? "Hide" : "Show";
        button.setAttribute("aria-pressed", String(visible));
        button.setAttribute("aria-label", `${visible ? "Hide" : "Show"} ${input.id === "new-password" ? "new password" : input.id === "confirm-password" ? "password confirmation" : "password"}`);
    });
});

const modes = {
    "/login": { title: "Sign in", description: "Sign in to continue to ChurnGuard.", button: "Sign in" },
    "/register": { title: "Create your account", description: "Create a private account for your ChurnGuard analyses.", button: "Create account" },
    "/forgot-password": { title: "Reset your password", description: "Enter your account email. If it matches an account, follow the reset instructions if they arrive.", button: "Send reset instructions" },
    "/reset-password": { title: "Choose a new password", description: "Reset links are single use and expire after a short period.", button: "Update password" }
};
const config = modes[mode] || modes["/login"];
document.title = `${config.title} — ChurnGuard`;
document.getElementById("auth-title").textContent = config.title;
document.getElementById("auth-description").textContent = config.description;
submit.textContent = config.button;

if (mode === "/register") {
    primaryLink.hidden = true;
    secondaryLink.href = "/login";
    secondaryLink.textContent = "Already have an account? Sign in";
    document.getElementById("auth-eyebrow").textContent = "CREATE A SECURE ACCOUNT";
    password.autocomplete = "new-password";
} else if (mode === "/forgot-password") {
    passwordField.hidden = true;
    password.required = false;
    primaryLink.hidden = true;
    secondaryLink.hidden = true;
    backLink.hidden = false;
} else if (mode === "/reset-password") {
    emailField.hidden = true;
    document.getElementById("email").required = false;
    passwordField.hidden = true;
    password.required = false;
    newPasswordField.hidden = false;
    newPassword.required = true;
    confirmPasswordField.hidden = false;
    confirmPassword.required = true;
    primaryLink.hidden = true;
    secondaryLink.hidden = true;
    backLink.hidden = false;
    if (!resetToken) {
        message.textContent = "This reset link is missing its token. Request a new password reset link.";
        submit.disabled = true;
    }
} else {
    primaryLink.href = "/register";
    secondaryLink.href = "/forgot-password";
}

function safeNext(value) {
    return value && value.startsWith("/") && !value.startsWith("//") && !value.includes("\\")
        ? value
        : "/dashboard";
}

form.addEventListener("submit", async (event) => {
    event.preventDefault();
    message.textContent = "";
    message.classList.remove("success");
    if (!form.reportValidity()) return;
    if (mode === "/reset-password" && newPassword.value !== confirmPassword.value) {
        message.textContent = "Passwords do not match.";
        confirmPassword.focus();
        return;
    }
    submit.disabled = true;
    submit.setAttribute("aria-busy", "true");
    const email = document.getElementById("email").value.trim();
    let url;
    let body;
    if (mode === "/login" || mode === "/register") {
        url = mode === "/login" ? "/auth/login" : "/auth/register";
        body = { email, password: password.value };
    } else if (mode === "/forgot-password") {
        url = "/auth/password-reset/request";
        body = { email };
    } else {
        url = "/auth/password-reset/confirm";
        body = { token: resetToken, new_password: newPassword.value, confirm_password: confirmPassword.value };
    }
    try {
        const response = await fetch(apiUrl(url), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "include",
            body: JSON.stringify(body)
        });
        const data = response.status === 204 ? {} : await response.json();
        if (!response.ok) {
            throw new Error(typeof data.detail === "string" ? data.detail : "Please check the information and try again.");
        }
        if (mode === "/login") {
            window.location.assign(safeNext(new URLSearchParams(location.search).get("next")));
            return;
        }
        message.classList.add("success");
        if (mode === "/register") {
            message.textContent = "Account created. You can now sign in.";
            window.setTimeout(() => window.location.assign("/login"), 900);
        } else if (mode === "/forgot-password") {
            message.textContent = data.message;
        } else {
            message.textContent = "Password updated. You can now sign in.";
            window.setTimeout(() => window.location.assign("/login"), 1000);
        }
    } catch (error) {
        message.textContent = error.message || "The request could not be completed.";
    } finally {
        submit.disabled = false;
        submit.removeAttribute("aria-busy");
    }
});
