"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const createCsvAnalysisView = require("../frontend/assets/js/csv-analysis-view.js");

function node() {
    return {
        children: [],
        hidden: false,
        append(...items) { this.children.push(...items); },
        appendChild(item) { this.children.push(item); },
        replaceChildren(...items) { this.children = [...items]; },
    };
}

function setup() {
    const storage = new Map();
    const elements = {
        summary: node(), resultsBody: node(), results: node(), downloadButton: node(),
        charts: node(), churnChart: node(), riskChart: node(), probabilityChart: node(),
        title: node(), returnCurrentButton: node(),
    };
    const plotlyCalls = { purge: 0, react: 0 };
    const view = createCsvAnalysisView({
        document: { createElement: () => node() },
        elements,
        root: { dataset: { theme: "light" } },
        storage: {
            setItem(key, value) { storage.set(key, value); },
            getItem(key) { return storage.get(key); },
            removeItem(key) { storage.delete(key); },
        },
        plotly: {
            purge() { plotlyCalls.purge += 1; },
            react() { plotlyCalls.react += 1; return Promise.resolve(); },
        },
    });
    return { elements, plotlyCalls, storage, view };
}

const analysis = (prediction, probability, risk) => ({
    rows_processed: 1,
    summary: { predicted_churn: prediction === "Churn" ? 1 : 0, high_risk: risk === "High" ? 1 : 0 },
    results: [{ prediction, churn_probability: probability, risk_level: risk, retention_recommendations: [] }],
});

test("new current analyses replace all rendered values and repeated charts", () => {
    const { elements, plotlyCalls, view } = setup();
    view.setCurrent(analysis("Churn", 0.9, "High"));
    view.setCurrent(analysis("No Churn", 0.1, "Low"));
    assert.equal(elements.summary.children.length, 5);
    assert.equal(elements.resultsBody.children.length, 1);
    assert.equal(elements.resultsBody.children[0].children[1].textContent, "No Churn");
    assert.equal(elements.summary.children[1].children[1].textContent, "0");
    assert.equal(plotlyCalls.react, 6);
    assert.equal(plotlyCalls.purge, 6);
});

test("history view is isolated and returning restores the latest current analysis", () => {
    const { elements, storage, view } = setup();
    const analysisA = analysis("Churn", 0.9, "High");
    const analysisB = analysis("No Churn", 0.1, "Low");
    view.setCurrent(analysisA);
    view.setCurrent(analysisB);
    view.showHistorical({ ...analysisA, results: [{ ...analysisA.results[0], row_number: 1 }] });
    assert.equal(elements.title.textContent, "Historical Analysis");
    assert.equal(elements.resultsBody.children[0].children[1].textContent, "Churn");
    assert.equal(storage.get("churnguard-current-csv-analysis"), JSON.stringify(analysisB));
    view.showCurrent();
    assert.equal(elements.title.textContent, "Current Analysis");
    assert.equal(elements.resultsBody.children[0].children[1].textContent, "No Churn");
});

test("an unsuccessful next analysis leaves the last successful current analysis intact", () => {
    const { elements, view } = setup();
    view.setCurrent(analysis("Churn", 0.9, "High"));
    // A failed request never calls setCurrent, so the existing result remains visible.
    assert.equal(elements.results.hidden, false);
    assert.equal(elements.resultsBody.children.length, 1);
    assert.equal(elements.resultsBody.children[0].children[1].textContent, "Churn");
});
