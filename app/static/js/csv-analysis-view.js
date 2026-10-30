"use strict";

function createCsvAnalysisView(options) {
    const {
        document,
        elements,
        plotly,
        root,
        storage,
        storageKey = "churnguard-current-csv-analysis",
    } = options;
    let currentAnalysis = null;
    let visibleResults = [];

    function clearPlots() {
        if (!plotly?.purge) return;
        [elements.churnChart, elements.riskChart, elements.probabilityChart].forEach((node) => {
            if (node) plotly.purge(node);
        });
    }

    function chartData(results) {
        const predictions = {
            Churn: results.filter((item) => item.prediction === "Churn").length,
            "No Churn": results.filter((item) => item.prediction === "No Churn").length,
        };
        const risks = {
            Low: results.filter((item) => item.risk_level === "Low").length,
            Medium: results.filter((item) => item.risk_level === "Medium").length,
            High: results.filter((item) => item.risk_level === "High").length,
        };
        const probabilities = results
            .map((item) => Number(item.churn_probability) * 100)
            .filter(Number.isFinite);
        return { predictions, risks, probabilities };
    }

    function renderCharts(results) {
        clearPlots();
        if (!elements.charts || !plotly?.react || !results.length) {
            if (elements.charts) elements.charts.hidden = true;
            return;
        }

        const isDark = root.dataset.theme === "dark";
        const textColor = isDark ? "#edf1fa" : "#172033";
        const gridColor = isDark ? "#30384b" : "#e1e6f0";
        const backgroundColor = isDark ? "#191f30" : "#ffffff";
        const { predictions, risks, probabilities } = chartData(results);
        const layout = {
            autosize: true,
            paper_bgcolor: backgroundColor,
            plot_bgcolor: backgroundColor,
            font: { color: textColor, family: "Arial, sans-serif" },
            margin: { t: 20, r: 20, b: 45, l: 45 },
            legend: { orientation: "h", y: -0.15 },
        };
        const config = { responsive: true, displaylogo: false };

        elements.charts.hidden = false;
        Promise.all([
            plotly.react(elements.churnChart, [{
                type: "pie",
                labels: Object.keys(predictions),
                values: Object.values(predictions),
                hole: 0.55,
                textinfo: "label+percent",
                hovertemplate: "%{label}: %{value} customers<extra></extra>",
            }], { ...layout, showlegend: true }, config),
            plotly.react(elements.riskChart, [{
                type: "bar",
                x: Object.keys(risks),
                y: Object.values(risks),
                marker: { color: ["#16a580", "#e99a35", "#e05268"] },
                hovertemplate: "%{x}: %{y} customers<extra></extra>",
            }], {
                ...layout,
                xaxis: { title: "Risk level", color: textColor },
                yaxis: { title: "Customers", color: textColor, gridcolor: gridColor, rangemode: "tozero" },
            }, config),
            plotly.react(elements.probabilityChart, [{
                type: "histogram",
                x: probabilities,
                nbinsx: 15,
                marker: { color: isDark ? "#938bff" : "#635bdb" },
                hovertemplate: "Probability: %{x:.1f}%<br>Customers: %{y}<extra></extra>",
            }], {
                ...layout,
                xaxis: { title: "Predicted churn probability (%)", range: [0, 100], color: textColor, gridcolor: gridColor },
                yaxis: { title: "Customers", color: textColor, gridcolor: gridColor, rangemode: "tozero" },
            }, config),
        ]).catch(() => {
            console.error("Unable to render CSV charts.");
        });
    }

    function render(data, mode) {
        const results = Array.isArray(data.results) ? data.results : [];
        const summary = data.summary || {};
        const counts = {
            rows_processed: data.rows_processed ?? data.row_count ?? results.length,
            predicted_churn: summary.predicted_churn ?? results.filter((item) => item.prediction === "Churn").length,
            high_risk: summary.high_risk ?? results.filter((item) => item.risk_level === "High").length,
            medium_risk: summary.medium_risk ?? results.filter((item) => item.risk_level === "Medium").length,
            low_risk: summary.low_risk ?? results.filter((item) => item.risk_level === "Low").length,
        };

        elements.summary.replaceChildren();
        elements.resultsBody.replaceChildren();
        visibleResults = results;

        Object.entries([
            ["Rows processed", counts.rows_processed],
            ["Predicted churn", counts.predicted_churn],
            ["High risk", counts.high_risk],
            ["Medium risk", counts.medium_risk],
            ["Low risk", counts.low_risk],
        ]).forEach(([, [label, value]]) => {
            const card = document.createElement("article");
            card.className = "metric-card";
            const heading = document.createElement("div");
            heading.className = "metric-label";
            heading.textContent = label;
            const number = document.createElement("strong");
            number.className = "metric-value";
            number.textContent = String(value);
            card.append(heading, number);
            elements.summary.appendChild(card);
        });

        results.forEach((item, index) => {
            const row = document.createElement("tr");
            const values = [
                item.customerID ?? item.row_number ?? index + 1,
                item.prediction,
                `${(Number(item.churn_probability) * 100).toFixed(2)}%`,
                item.risk_level,
                item.actual_Churn ?? "—",
                Array.isArray(item.retention_recommendations)
                    ? item.retention_recommendations.join(" ")
                    : "No recommendations available",
            ];
            values.forEach((value) => {
                const cell = document.createElement("td");
                cell.textContent = String(value);
                row.appendChild(cell);
            });
            elements.resultsBody.appendChild(row);
        });

        elements.title.textContent = mode === "historical" ? "Historical Analysis" : "Current Analysis";
        elements.returnCurrentButton.hidden = mode !== "historical";
        elements.results.hidden = false;
        elements.downloadButton.hidden = results.length === 0;
        renderCharts(results);
    }

    function setCurrent(data) {
        currentAnalysis = data;
        try {
            storage?.setItem(storageKey, JSON.stringify(data));
        } catch (error) {
            // Keep the current analysis available in memory if browser storage is full.
        }
        render(data, "current");
    }

    function restoreCurrent() {
        if (!currentAnalysis) {
            try {
                const saved = storage?.getItem(storageKey);
                if (saved) currentAnalysis = JSON.parse(saved);
            } catch (error) {
                currentAnalysis = null;
            }
        }
        if (!currentAnalysis || !Array.isArray(currentAnalysis.results)) return false;
        render(currentAnalysis, "current");
        return true;
    }

    function showHistorical(data) {
        render(data, "historical");
    }

    function showCurrent() {
        if (restoreCurrent()) return true;
        clearPlots();
        elements.summary.replaceChildren();
        elements.resultsBody.replaceChildren();
        elements.results.hidden = true;
        elements.downloadButton.hidden = true;
        elements.returnCurrentButton.hidden = true;
        return false;
    }

    function clearSavedCurrent() {
        currentAnalysis = null;
        visibleResults = [];
        try { storage?.removeItem(storageKey); } catch (error) {}
    }

    return {
        setCurrent,
        restoreCurrent,
        showHistorical,
        showCurrent,
        clearSavedCurrent,
        getVisibleResults: () => visibleResults,
    };
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = createCsvAnalysisView;
} else {
    window.createCsvAnalysisView = createCsvAnalysisView;
}
