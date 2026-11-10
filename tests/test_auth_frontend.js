"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const source = fs.readFileSync(path.join(__dirname, "../frontend/assets/js/auth.js"), "utf8");

async function submitAuthForm({ configuredBase, resetLink } = {}) {
    const elements = new Map();
    const listeners = new Map();
    const resetUrl = resetLink ? new URL(resetLink) : null;
    const getElement = (id) => {
        if (!elements.has(id)) {
            elements.set(id, {
                id,
                value: id === "email" ? "person@example.com"
                    : id === "new-password" || id === "confirm-password" ? "new-secure-password-123" : "",
                dataset: {},
                classList: { add() {}, remove() {} },
                addEventListener(name, handler) { listeners.set(`${id}:${name}`, handler); },
                reportValidity() { return true; },
                setAttribute() {},
                removeAttribute() {},
                focus() {},
                append() {},
                textContent: "",
            });
        }
        return elements.get(id);
    };
    const location = {
        pathname: resetUrl ? resetUrl.pathname : "/forgot-password",
        search: "",
        hash: resetUrl ? resetUrl.hash : "",
        origin: resetUrl ? resetUrl.origin : "https://frontend.example",
        href: resetUrl ? resetUrl.href : "https://frontend.example/forgot-password",
        assign() {},
    };
    let requestedUrl;
    let requestedBody;
    let replacedUrl;
    const document = {
        documentElement: { dataset: {} },
        getElementById: getElement,
        querySelector(selector) {
            return selector === 'meta[name="api-base-url"]' ? { content: configuredBase } : null;
        },
        querySelectorAll() { return []; },
        createElement() { return getElement("created-link"); },
    };
    const sandbox = {
        document,
        location,
        window: { location, setTimeout() {}, },
        history: { replaceState(_state, _title, url) { replacedUrl = url; } },
        localStorage: { getItem() { return null; }, setItem() {} },
        URL,
        URLSearchParams,
        fetch: async (url, options) => {
            requestedUrl = url;
            requestedBody = JSON.parse(options.body);
            return { status: 200, ok: true, json: async () => ({ message: "generic" }) };
        },
    };
    vm.runInNewContext(source, sandbox, { filename: "auth.js" });
    await listeners.get("auth-form:submit")({ preventDefault() {} });
    return { requestedUrl, requestedBody, replacedUrl };
}

async function submittedRequestUrl(configuredBase) {
    return (await submitAuthForm({ configuredBase })).requestedUrl;
}

test("forgot-password uses the current origin for blank or invalid API bases", async (t) => {
    for (const value of ["", undefined, null, "null", "undefined", "__BACKEND_URL__", "not a url", "https://api.example/path"]) {
        await t.test(String(value), async () => {
            assert.equal(
                await submittedRequestUrl(value),
                "https://frontend.example/auth/password-reset/request",
            );
        });
    }
});

test("reset page extracts the URL fragment token and posts it unchanged", async () => {
    const token = "generated_token-abc123";
    const result = await submitAuthForm({
        resetLink: `https://frontend.example/reset-password#token=${encodeURIComponent(token)}`,
    });
    assert.equal(result.requestedUrl, "https://frontend.example/auth/password-reset/confirm");
    assert.deepEqual(result.requestedBody, {
        token,
        new_password: "new-secure-password-123",
        confirm_password: "new-secure-password-123",
    });
    assert.equal(result.replacedUrl, "/reset-password");
    assert.equal(result.replacedUrl.includes(token), false);
});

test("forgot-password uses a configured API origin and normalizes trailing slashes", async () => {
    for (const base of ["https://api.example", "https://api.example/", "https://api.example////"]) {
        assert.equal(
            await submittedRequestUrl(base),
            "https://api.example/auth/password-reset/request",
        );
    }
});
