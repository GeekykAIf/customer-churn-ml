"use strict";

const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const link = fs.readFileSync(0, "utf8").trim();
const parsedLink = new URL(link);
const source = fs.readFileSync(path.join(__dirname, "../frontend/assets/js/auth.js"), "utf8");
const elements = new Map();
const listeners = new Map();

function getElement(id) {
    if (!elements.has(id)) {
        elements.set(id, {
            id,
            value: id === "new-password" || id === "confirm-password" ? "e2e-new-password-123" : "",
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
}

let requestUrl;
let requestBody;
let historyUrl;
const location = {
    pathname: parsedLink.pathname,
    search: parsedLink.search,
    hash: parsedLink.hash,
    origin: parsedLink.origin,
    href: parsedLink.href,
    assign() {},
};
const document = {
    documentElement: { dataset: {} },
    getElementById: getElement,
    querySelector(selector) {
        return selector === 'meta[name="api-base-url"]' ? { content: "" } : null;
    },
    querySelectorAll() { return []; },
    createElement() { return getElement("created-link"); },
};
const sandbox = {
    document,
    location,
    window: { location, setTimeout() {} },
    history: { replaceState(_state, _title, url) { historyUrl = url; } },
    localStorage: { getItem() { return null; }, setItem() {} },
    URL,
    URLSearchParams,
    fetch: async (url, options) => {
        requestUrl = url;
        requestBody = JSON.parse(options.body);
        return { status: 200, ok: true, json: async () => ({ message: "ok" }) };
    },
};

vm.runInNewContext(source, sandbox, { filename: "auth.js" });
Promise.resolve(listeners.get("auth-form:submit")({ preventDefault() {} })).then(() => {
    const result = {
        requestUrl,
        requestBodyFields: Object.keys(requestBody || {}).sort(),
        hasResetToken: typeof requestBody?.token === "string" && requestBody.token.length > 0,
        hasNewPassword: typeof requestBody?.new_password === "string" && requestBody.new_password.length > 0,
        historyUrl,
    };
    // The end-to-end pytest opts into an in-memory handoff; normal/manual use
    // reports field presence only and never prints the reset token or password.
    if (process.argv.includes("--test-handoff")) result.testRequestBody = requestBody;
    process.stdout.write(JSON.stringify(result));
}).catch(() => {
    process.exitCode = 1;
});
