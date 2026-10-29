
/* ChurnGuard — Interactive Dashboard + Animations */

"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const root = document.documentElement;
    let csrfToken = null;

    async function authFetch(url, options = {}) {
        const headers = new Headers(options.headers || {});
        const method = (options.method || "GET").toUpperCase();
        if (method !== "GET" && method !== "HEAD") {
            if (!csrfToken) {
                const csrfResponse = await fetch("/auth/csrf");
                if (csrfResponse.status === 401) {
                    window.location.assign("/login?next=" + encodeURIComponent(window.location.pathname));
                    throw new Error("Please sign in to continue.");
                }
                if (!csrfResponse.ok) throw new Error("Could not prepare a secure request.");
                csrfToken = (await csrfResponse.json()).csrf_token;
            }
            headers.set("X-CSRF-Token", csrfToken);
        }
        const response = await fetch(url, { ...options, headers });
        if (response.status === 401) {
            window.location.assign("/login?next=" + encodeURIComponent(window.location.pathname));
        }
        return response;
    }

    fetch("/auth/me").then(async (response) => {
        if (response.ok) {
            const user = await response.json();
            const accountLink = document.getElementById("account-email");
            if (accountLink) accountLink.textContent = user.email;
        }
    }).catch(() => {});

    document.getElementById("logout-button")?.addEventListener("click", async () => {
        try {
            await authFetch("/auth/logout", { method: "POST" });
        } finally {
            window.location.assign("/");
        }
    });

    const themeToggle = document.getElementById("theme-toggle");
    const themeIcon = document.getElementById("theme-icon");
    const themeLabel = document.getElementById("theme-label");

    const menuButton = document.getElementById("mobile-menu");
    const sidebar = document.getElementById("sidebar");

    const form = document.getElementById("prediction-form");
    const predictButton = document.getElementById("predict-button");
    const resultContainer = document.getElementById("prediction-result");
    const resultPlaceholder = document.getElementById("result-placeholder");

    const sampleNewButton = document.getElementById("sample-new");
    const sampleExistingButton = document.getElementById("sample-existing");

    const defaultButtonText = "Analyze customer";
    const prefersReducedMotion = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    /* --------------------------------------------------
       THEME SWITCHING
    -------------------------------------------------- */

    function applyTheme(theme) {
        const selectedTheme = theme === "dark" ? "dark" : "light";

        root.dataset.theme = selectedTheme;

        if (themeIcon) {
            themeIcon.textContent = selectedTheme === "dark" ? "☀" : "☾";
        }

        if (themeLabel) {
            themeLabel.textContent = selectedTheme === "dark"
                ? "Light mode"
                : "Dark mode";
        }

        if (themeToggle) {
            themeToggle.setAttribute(
                "aria-label",
                selectedTheme === "dark"
                    ? "Switch to light theme"
                    : "Switch to dark theme"
            );
        }

        document.querySelector('meta[name="theme-color"]')
            ?.setAttribute(
                "content",
                selectedTheme === "dark" ? "#0b1120" : "#f6f7fb"
            );

        try {
            localStorage.setItem("churnguard-theme", selectedTheme);
        } catch (error) {
            // The theme still works for this page.
        }
    }

    applyTheme(root.dataset.theme || "light");

    themeToggle?.addEventListener("click", () => {
        applyTheme(root.dataset.theme === "dark" ? "light" : "dark");
    });

    /* --------------------------------------------------
       MOBILE NAVIGATION
    -------------------------------------------------- */

    menuButton?.addEventListener("click", () => {
        const isOpen = sidebar.classList.toggle("open");
        menuButton.setAttribute("aria-expanded", String(isOpen));
    });

    document.querySelectorAll(".nav-item").forEach((link) => {
        link.addEventListener("click", () => {
            document.querySelectorAll(".nav-item").forEach((item) => {
                item.classList.toggle("active", item === link);
            });

            sidebar?.classList.remove("open");
            menuButton?.setAttribute("aria-expanded", "false");
        });
    });

    /* --------------------------------------------------
       SMALL DOM HELPERS
    -------------------------------------------------- */

    function createElement(tag, className, text) {
        const element = document.createElement(tag);

        if (className) {
            element.className = className;
        }

        if (text !== undefined) {
            element.textContent = text;
        }

        return element;
    }

    function animateIntoView(element) {
        element.classList.remove("cg-result-enter");
        void element.offsetWidth;
        element.classList.add("cg-result-enter");
    }

    function showMessage(message, isError = false) {
        resultPlaceholder.hidden = true;
        resultContainer.replaceChildren();

        const heading = createElement(
            "h3",
            "",
            isError ? "Prediction unavailable" : "Notice"
        );

        const paragraph = createElement("p", "", message);

        resultContainer.append(heading, paragraph);
        resultContainer.hidden = false;

        animateIntoView(resultContainer);
    }

    /* --------------------------------------------------
       DYNAMIC RETENTION SUGGESTIONS
       These are rule-based recommendations, not a
       separate AI recommendation model.
    -------------------------------------------------- */

    function generateRetentionSuggestions(customer, result) {
        const suggestions = [];
        const risk = String(result.risk_level || "").toLowerCase();
        const isChurning = result.prediction === "Churn";

        if (!isChurning && risk === "low") {
            suggestions.push({
                title: "Maintain customer satisfaction",
                detail:
                    "Continue monitoring service quality and customer " +
                    "engagement to help maintain the current relationship."
            });
        }

        if (isChurning || risk === "high" || risk === "medium") {
            if (customer.Contract === "Month-to-month") {
                suggestions.push({
                    title: "Review contract options",
                    detail:
                        "Consider offering a suitable annual plan or " +
                        "contract incentive if it benefits the customer."
                });
            }

            if (Number(customer.tenure) < 12) {
                suggestions.push({
                    title: "Strengthen customer onboarding",
                    detail:
                        "Check whether the customer understands their plan, " +
                        "billing, and available services. Offer help early."
                });
            }

            if (Number(customer.MonthlyCharges) >= 80) {
                suggestions.push({
                    title: "Review monthly charges",
                    detail:
                        "Review the current plan and explain any suitable " +
                        "lower-cost options or available discounts."
                });
            }

            if (customer.TechSupport === "No" &&
                customer.InternetService !== "No") {
                suggestions.push({
                    title: "Offer technical support",
                    detail:
                        "Explain available technical support options and " +
                        "help resolve any service difficulties."
                });
            }

            if (customer.OnlineSecurity === "No" &&
                customer.InternetService !== "No") {
                suggestions.push({
                    title: "Review security needs",
                    detail:
                        "Explain available online security options if " +
                        "they are relevant to the customer's needs."
                });
            }

            if (customer.OnlineBackup === "No" &&
                customer.InternetService !== "No") {
                suggestions.push({
                    title: "Explain backup options",
                    detail:
                        "Ask whether the customer needs online backup " +
                        "and explain the available service options."
                });
            }

            if (customer.PaymentMethod === "Electronic check") {
                suggestions.push({
                    title: "Review payment experience",
                    detail:
                        "Check whether the customer has billing concerns " +
                        "and explain the available payment methods."
                });
            }
        }

        if (suggestions.length === 0) {
            suggestions.push({
                title: "Continue proactive engagement",
                detail:
                    "Monitor customer feedback, review service needs, " +
                    "and address concerns before they become problems."
            });
        }

        return suggestions.slice(0, 5);
    }

    function renderRetentionSuggestions(customer, result) {
        const section = createElement("section", "retention-section");
        const heading = createElement("h4", "", "Retention suggestions");

        const intro = createElement(
            "p",
            "retention-intro",
            "Suggested actions based on this customer's profile and prediction."
        );

        const list = createElement("div", "retention-list");

        const suggestions = generateRetentionSuggestions(customer, result);

        suggestions.forEach((suggestion, index) => {
            const item = createElement("article", "retention-item");
            const number = createElement(
                "span",
                "retention-number",
                String(index + 1).padStart(2, "0")
            );

            const content = createElement("div", "retention-content");
            const title = createElement("h5", "", suggestion.title);
            const detail = createElement("p", "", suggestion.detail);

            content.append(title, detail);
            item.append(number, content);
            list.append(item);
        });

        section.append(heading, intro, list);
        return section;
    }

    /* --------------------------------------------------
       ANIMATED CHURN PROBABILITY METER
    -------------------------------------------------- */

    function createProbabilityMeter(probability, riskLevel) {
        const wrapper = createElement("div", "probability-meter-block");

        const headingRow = createElement("div", "probability-meter-heading");
        const label = createElement("span", "", "Churn probability");
        const value = createElement(
            "strong",
            "probability-meter-value",
            "0.00%"
        );

        headingRow.append(label, value);

        const track = createElement("div", "probability-meter-track");
        track.setAttribute("role", "progressbar");
        track.setAttribute("aria-label", "Estimated churn probability");
        track.setAttribute("aria-valuemin", "0");
        track.setAttribute("aria-valuemax", "100");
        track.setAttribute("aria-valuenow", String(probability));

        const fill = createElement(
            "span",
            `probability-meter-fill risk-${riskLevel}`
        );

        fill.style.width = "0%";
        track.append(fill);

        const scale = createElement("div", "probability-meter-scale");
        scale.append(
            createElement("span", "", "0%"),
            createElement("span", "", "50%"),
            createElement("span", "", "100%")
        );

        wrapper.append(headingRow, track, scale);

        requestAnimationFrame(() => {
            fill.style.width = `${probability}%`;

            if (prefersReducedMotion) {
                value.textContent = `${probability.toFixed(2)}%`;
            } else {
                animateNumber(value, 0, probability, 850, "%");
            }
        });

        return wrapper;
    }

    /* --------------------------------------------------
       NUMBER COUNTER ANIMATION
    -------------------------------------------------- */

    function animateNumber(
        element,
        start,
        end,
        duration = 900,
        suffix = "%"
    ) {
        if (prefersReducedMotion) {
            element.textContent = `${end.toFixed(2)}${suffix}`;
            return;
        }

        const startTime = performance.now();

        function update(currentTime) {
            const progress = Math.min(
                (currentTime - startTime) / duration,
                1
            );

            // Smooth ease-out curve.
            const eased = 1 - Math.pow(1 - progress, 3);
            const current = start + (end - start) * eased;

            element.textContent = `${current.toFixed(2)}${suffix}`;

            if (progress < 1) {
                requestAnimationFrame(update);
            } else {
                element.textContent = `${end.toFixed(2)}${suffix}`;
            }
        }

        requestAnimationFrame(update);
    }

    function initialiseMetricCounters() {
        const metricValues = document.querySelectorAll(".metric-value");

        metricValues.forEach((element) => {
            if (element.dataset.counterReady === "true") {
                return;
            }

            const match = element.textContent.trim().match(/^([\d.]+)(.*)$/);

            if (!match) {
                return;
            }

            const finalValue = Number(match[1]);
            const suffix = match[2] || "";

            if (!Number.isFinite(finalValue)) {
                return;
            }

            element.dataset.counterReady = "true";
            element.dataset.counterValue = String(finalValue);
            element.dataset.counterSuffix = suffix;
            element.dataset.counterAnimated = "false";

            element.textContent = `0.00${suffix}`;
        });

        if (!("IntersectionObserver" in window)) {
            metricValues.forEach(animateMetricCounter);
            return;
        }

        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    animateMetricCounter(entry.target);
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.35 });

        metricValues.forEach((element) => observer.observe(element));
    }

    function animateMetricCounter(element) {
        if (element.dataset.counterAnimated === "true") {
            return;
        }

        const end = Number(element.dataset.counterValue);
        const suffix = element.dataset.counterSuffix || "";

        if (!Number.isFinite(end)) {
            return;
        }

        element.dataset.counterAnimated = "true";
        animateNumber(element, 0, end, 1100, suffix);
    }

    /* --------------------------------------------------
       SCROLL REVEAL ANIMATION
    -------------------------------------------------- */

    function initialiseScrollReveal() {
        const revealTargets = document.querySelectorAll(
            ".section-block, .metric-card, .prediction-panel, " +
            ".result-panel, .welcome-banner, .footer"
        );

        revealTargets.forEach((element, index) => {
            element.classList.add("cg-reveal");

            if (element.classList.contains("metric-card")) {
                element.style.setProperty(
                    "--cg-reveal-delay",
                    `${(index % 4) * 70}ms`
                );
            }
        });

        if (prefersReducedMotion || !("IntersectionObserver" in window)) {
            revealTargets.forEach((element) => {
                element.classList.add("cg-revealed");
            });
            return;
        }

        const observer = new IntersectionObserver((entries) => {
            entries.forEach((entry) => {
                if (entry.isIntersecting) {
                    entry.target.classList.add("cg-revealed");
                    observer.unobserve(entry.target);
                }
            });
        }, {
            threshold: 0.12,
            rootMargin: "0px 0px -35px 0px"
        });

        revealTargets.forEach((element) => observer.observe(element));
    }

    initialiseMetricCounters();
    initialiseScrollReveal();


    async function loadShapExplanation(section, customer) {
        const loading = section.querySelector(".shap-loading");

        try {
            const response = await authFetch("/explain", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(customer)
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.detail || "Could not calculate SHAP explanations."
                );
            }

            loading.remove();

            const note = createElement(
                "p",
                "shap-intro",
                data.interpretation_note
            );
            section.append(note);

            const list = createElement("div", "shap-feature-list");

            data.top_features.forEach((item) => {
                const row = createElement("div", "shap-feature-row");
                const name = createElement("span", "shap-feature-name", item.feature);
                const value = createElement(
                    "span",
                    "shap-feature-value",
                    `${item.contribution > 0 ? "+" : ""}${item.contribution.toFixed(4)}`
                );

                const direction = item.contribution >= 0 ? "toward" : "away";
                const barTrack = createElement("div", "shap-bar-track");
                const bar = createElement(
                    "div",
                    `shap-bar shap-bar-${direction}`
                );

                const maxMagnitude = Math.max(
                    ...data.top_features.map((feature) =>
                        Math.abs(feature.contribution)
                    ),
                    0.0001
                );

                bar.style.width =
                    `${Math.abs(item.contribution) / maxMagnitude * 100}%`;

                barTrack.append(bar);
                row.append(name, value, barTrack);
                list.append(row);
            });

            section.append(list);
        } catch (error) {
            loading.textContent =
                `SHAP explanation unavailable: ${error.message}`;
        }
    }


    /* --------------------------------------------------
       DISPLAY PREDICTION RESULTS
    -------------------------------------------------- */

    function showPrediction(result, customer) {
        const probability = Number(result.churn_probability) * 100;
        const riskLevel = String(result.risk_level || "").toLowerCase();

        if (
            !Number.isFinite(probability) ||
            probability < 0 ||
            probability > 100 ||
            !["low", "medium", "high"].includes(riskLevel) ||
            !["Churn", "No Churn"].includes(result.prediction)
        ) {
            throw new Error(
                "The server returned an unexpected prediction format."
            );
        }

        resultContainer.replaceChildren();

        const shapResultContainer =
	document.getElementById("shap-result-container");

	if (shapResultContainer) {
	shapResultContainer.replaceChildren();
	shapResultContainer.hidden = true;
	}
        resultPlaceholder.hidden = true;

        const heading = createElement("h3", "", "Prediction results");
        const label = createElement("p", "result-field-label", "Model prediction");

        const outcome = createElement(
            "p",
            `prediction-outcome ${result.prediction === "Churn"
                ? "outcome-churn"
                : "outcome-stable"}`,
            result.prediction
        );

        const probabilityLabel = createElement(
            "p",
            "result-field-label",
            "Estimated churn probability"
        );

        const probabilityValue = createElement(
            "p",
            "probability",
            `${probability.toFixed(2)}%`
        );

        const riskBadge = createElement(
            "span",
            `risk-label risk-${riskLevel}`,
            `${riskLevel[0].toUpperCase()}${riskLevel.slice(1)} risk`
        );

        const explanation = createElement(
            "p",
            "prediction-explanation",
            result.prediction === "Churn"
                ? "The model predicts that this customer may churn. Review their needs and service experience."
                : "The model predicts that this customer will not churn. Continue monitoring satisfaction and engagement."
        );

        const disclaimer = createElement(
            "p",
            "prediction-disclaimer",
            "This is a model estimate, not a guarantee of future behavior."
        );

        const meter = createProbabilityMeter(probability, riskLevel);
        const retention = renderRetentionSuggestions(customer, result);


        const shapSection = createElement("section", "shap-explanation");
        const shapHeading = createElement(
            "h4",
            "",
            "Why did the model make this prediction?"
        );

        const shapIntro = createElement(
            "p",
            "shap-intro",
            "Feature contributions explain which inputs push the model's raw score toward or away from churn."
        );

        const shapLoading = createElement(
            "p",
            "shap-loading",
            "Calculating feature contributions..."
        );

        shapSection.append(shapHeading, shapIntro, shapLoading);

        loadShapExplanation(shapSection, customer);

	resultContainer.append(
	heading,
	label,
	outcome,
	probabilityLabel,
	probabilityValue,
	riskBadge,
	meter,
	explanation,
	retention,
	disclaimer
	);

	if (shapResultContainer) {
	    shapResultContainer.replaceChildren(shapSection);
	    shapResultContainer.hidden = false;
	}

        resultContainer.hidden = false;
        animateIntoView(resultContainer);

        resultContainer.scrollIntoView({
            behavior: prefersReducedMotion ? "auto" : "smooth",
            block: "nearest"
        });
    }

    /* --------------------------------------------------
       FORM DATA CONVERSION
    -------------------------------------------------- */

    function collectCustomerData() {
        const formData = new FormData(form);
        const customer = {};

        const integerFields = ["SeniorCitizen", "tenure"];
        const decimalFields = ["MonthlyCharges", "TotalCharges"];

        for (const [key, value] of formData.entries()) {
            if (integerFields.includes(key)) {
                customer[key] = Number.parseInt(value, 10);
            } else if (decimalFields.includes(key)) {
                customer[key] = Number.parseFloat(value);
            } else {
                customer[key] = value;
            }
        }

        return customer;
    }

    /* --------------------------------------------------
       LOADING STATE
    -------------------------------------------------- */

    function setLoading(isLoading) {
        predictButton.disabled = isLoading;
        predictButton.setAttribute("aria-busy", String(isLoading));

        predictButton.replaceChildren();

        if (isLoading) {
            const spinner = createElement("span", "cg-spinner");
            spinner.setAttribute("aria-hidden", "true");

            const label = createElement("span", "", "Analyzing customer...");

            predictButton.append(spinner, label);
            return;
        }

        const label = createElement("span", "", defaultButtonText);
        const arrow = createElement("span", "", "→");
        arrow.setAttribute("aria-hidden", "true");

        predictButton.append(label, arrow);
    }

    /* --------------------------------------------------
       CALL THE EXISTING FASTAPI /predict ENDPOINT
    -------------------------------------------------- */

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        if (!form.reportValidity()) {
            return;
        }

        const customer = collectCustomerData();

        setLoading(true);
        resultContainer.hidden = true;
        resultPlaceholder.hidden = false;
        resultPlaceholder.classList.add("cg-loading-placeholder");

        try {
            const response = await authFetch("/predict", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(customer)
            });

            let result;

            try {
                result = await response.json();
            } catch (error) {
                throw new Error("The server returned an invalid response.");
            }

            if (!response.ok) {
                const message = typeof result.detail === "string"
                    ? result.detail
                    : "The prediction request failed.";

                throw new Error(message);
            }

            showPrediction(result, customer);

        } catch (error) {
            showMessage(
                error.message || "Unable to connect to the prediction service.",
                true
            );
        } finally {
            resultPlaceholder.classList.remove("cg-loading-placeholder");
            setLoading(false);
        }
    });

    /* --------------------------------------------------
       SAMPLE CUSTOMER PROFILES
    -------------------------------------------------- */

    function setFormValues(values) {
        for (const [name, value] of Object.entries(values)) {
            const field = form.elements.namedItem(name);

            if (field) {
                field.value = String(value);
            }
        }

        resultContainer.replaceChildren();
        resultContainer.hidden = true;
        resultPlaceholder.hidden = false;

        form.scrollIntoView({
            behavior: prefersReducedMotion ? "auto" : "smooth",
            block: "start"
        });
    }

    sampleNewButton?.addEventListener("click", () => {
        setFormValues({
            gender: "Female",
            SeniorCitizen: 0,
            Partner: "No",
            Dependents: "No",
            tenure: 2,
            PhoneService: "Yes",
            MultipleLines: "No",
            InternetService: "Fiber optic",
            OnlineSecurity: "No",
            OnlineBackup: "No",
            DeviceProtection: "No",
            TechSupport: "No",
            StreamingTV: "No",
            StreamingMovies: "No",
            Contract: "Month-to-month",
            PaperlessBilling: "Yes",
            PaymentMethod: "Electronic check",
            MonthlyCharges: 85.50,
            TotalCharges: 171.00
        });
    });

    sampleExistingButton?.addEventListener("click", () => {
        setFormValues({
            gender: "Male",
            SeniorCitizen: 0,
            Partner: "Yes",
            Dependents: "Yes",
            tenure: 60,
            PhoneService: "Yes",
            MultipleLines: "Yes",
            InternetService: "DSL",
            OnlineSecurity: "Yes",
            OnlineBackup: "Yes",
            DeviceProtection: "Yes",
            TechSupport: "Yes",
            StreamingTV: "Yes",
            StreamingMovies: "Yes",
            Contract: "Two year",
            PaperlessBilling: "No",
            PaymentMethod: "Credit card (automatic)",
            MonthlyCharges: 75.25,
            TotalCharges: 4515.00
        });
    });

    /* --------------------------------------------------
       RESET FORM
    -------------------------------------------------- */

    form.addEventListener("reset", () => {
        window.setTimeout(() => {
            resultContainer.replaceChildren();
            resultContainer.hidden = true;
            resultPlaceholder.hidden = false;
        }, 0);
    });

    /* --------------------------------------------------
       ACTIVE NAVIGATION ON SCROLL
    -------------------------------------------------- */

    const sections = document.querySelectorAll(
        "#overview, #prediction"
    );

    if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver((entries) => {
            const visible = entries
                .filter((entry) => entry.isIntersecting)
                .sort((a, b) => b.intersectionRatio - a.intersectionRatio);

            if (!visible.length) {
                return;
            }

            const currentId = visible[0].target.id;
            const activeLink = document.querySelector(
                `.nav-item[href="#${currentId}"]`
            );

            if (activeLink) {
                document.querySelectorAll(".nav-item").forEach((link) => {
                    link.classList.toggle("active", link === activeLink);
                });
            }
        }, {
            rootMargin: "-15% 0px -65% 0px",
            threshold: [0, 0.2, 0.5]
        });


        sections.forEach((section) => observer.observe(section));
    }

    /* --------------------------------------------------
       CSV BULK PREDICTION
    -------------------------------------------------- */
    const csvForm = document.getElementById("csv-prediction-form");
    const csvFileInput = document.getElementById("csv-file");
    const csvSubmitButton = document.getElementById("csv-submit-button");
    const csvSubmitLabel = document.getElementById("csv-submit-label");
    const csvDownloadButton = document.getElementById("csv-download-button");
    const csvStatus = document.getElementById("csv-status");
    const csvResults = document.getElementById("csv-results");
    const csvSummary = document.getElementById("csv-summary");
    const csvResultsBody = document.getElementById("csv-results-body");

    const csvCharts = document.getElementById("csv-charts");

    function renderCsvCharts(results) {
        if (!csvCharts || !window.Plotly || !results.length) {
            return;
        }

        const isDark = root.dataset.theme === "dark";
        const textColor = isDark ? "#edf1fa" : "#172033";
        const gridColor = isDark ? "#30384b" : "#e1e6f0";
        const backgroundColor = isDark ? "#191f30" : "#ffffff";

        const predictions = {
            "Churn": results.filter(
                (item) => item.prediction === "Churn"
            ).length,
            "No Churn": results.filter(
                (item) => item.prediction === "No Churn"
            ).length
        };

        const risks = {
            "Low": results.filter(
                (item) => item.risk_level === "Low"
            ).length,
            "Medium": results.filter(
                (item) => item.risk_level === "Medium"
            ).length,
            "High": results.filter(
                (item) => item.risk_level === "High"
            ).length
        };

        const probabilities = results
            .map((item) => Number(item.churn_probability) * 100)
            .filter((value) => Number.isFinite(value));

        const commonLayout = {
            autosize: true,
            paper_bgcolor: backgroundColor,
            plot_bgcolor: backgroundColor,
            font: {
                color: textColor,
                family: "Arial, sans-serif"
            },
            margin: { t: 20, r: 20, b: 45, l: 45 },
            legend: { orientation: "h", y: -0.15 }
        };

        const config = {
            responsive: true,
            displaylogo: false
        };

        const breakdownElement =
            document.getElementById("churn-breakdown-chart");

        const riskElement =
            document.getElementById("risk-distribution-chart");

        const probabilityElement =
            document.getElementById("probability-distribution-chart");

        const plots = [
            Plotly.react(
                breakdownElement,
                [{
                    type: "pie",
                    labels: Object.keys(predictions),
                    values: Object.values(predictions),
                    hole: 0.55,
                    textinfo: "label+percent",
                    hovertemplate:
                        "%{label}: %{value} customers<extra></extra>"
                }],
                {
                    ...commonLayout,
                    showlegend: true
                },
                config
            ),

            Plotly.react(
                riskElement,
                [{
                    type: "bar",
                    x: Object.keys(risks),
                    y: Object.values(risks),
                    marker: {
                        color: ["#16a580", "#e99a35", "#e05268"]
                    },
                    hovertemplate:
                        "%{x}: %{y} customers<extra></extra>"
                }],
                {
                    ...commonLayout,
                    xaxis: {
                        title: "Risk level",
                        color: textColor
                    },
                    yaxis: {
                        title: "Customers",
                        color: textColor,
                        gridcolor: gridColor,
                        rangemode: "tozero"
                    }
                },
                config
            ),

            Plotly.react(
                probabilityElement,
                [{
                    type: "histogram",
                    x: probabilities,
                    nbinsx: 15,
                    marker: {
                        color: isDark ? "#938bff" : "#635bdb"
                    },
                    hovertemplate:
                        "Probability: %{x:.1f}%<br>" +
                        "Customers: %{y}<extra></extra>"
                }],
                {
                    ...commonLayout,
                    xaxis: {
                        title: "Predicted churn probability (%)",
                        range: [0, 100],
                        color: textColor,
                        gridcolor: gridColor
                    },
                    yaxis: {
                        title: "Customers",
                        color: textColor,
                        gridcolor: gridColor,
                        rangemode: "tozero"
                    }
                },
                config
            )
        ];

        csvCharts.hidden = false;

        Promise.all(plots).catch((error) => {
            console.error("Unable to render CSV charts:", error);
        });
    }


    let latestCsvResults = [];
    let validatedCsvFingerprint = null;

    async function csvFileFingerprint(file) {
        const bytes = await file.arrayBuffer();
        const digest = await crypto.subtle.digest("SHA-256", bytes);
        return Array.from(new Uint8Array(digest), (byte) =>
            byte.toString(16).padStart(2, "0")
        ).join("");
    }

    csvFileInput?.addEventListener("change", () => {
        validatedCsvFingerprint = null;
        csvSubmitLabel.textContent = "Validate CSV";
        csvStatus.textContent = "";
        csvResults.hidden = true;
        csvDownloadButton.hidden = true;
    });

    if (csvForm) {
        csvForm.addEventListener("submit", async (event) => {
            event.preventDefault();

            const file = csvFileInput.files[0];

            if (!file) {
                csvStatus.textContent = "Please select a CSV file.";
                return;
            }

            if (!file.name.toLowerCase().endsWith(".csv")) {
                csvStatus.textContent = "Please select a file with a .csv extension.";
                return;
            }

            if (file.size > 5 * 1024 * 1024) {
                csvStatus.textContent = "The maximum upload size is 5 MB.";
                return;
            }

            csvSubmitButton.disabled = true;
            let fileFingerprint;
            try {
                fileFingerprint = await csvFileFingerprint(file);
            } catch (error) {
                csvSubmitButton.disabled = false;
                csvStatus.textContent = "Unable to read this CSV file. Please select it again.";
                return;
            }
            const isValidatedFile = validatedCsvFingerprint === fileFingerprint;
            csvStatus.textContent = isValidatedFile
                ? "Analyzing customers…"
                : "Validating CSV…";

            try {
                const formData = new FormData();
                formData.append("file", file);
                const response = await authFetch(
                    isValidatedFile ? "/predict/csv" : "/validate/csv",
                    {
                    method: "POST",
                    body: formData
                    }
                );

                const data = await response.json();

                if (!response.ok) {
                    const detail = data.detail;
                    let message;
                    if (typeof detail === "string") {
                        message = detail;
                    } else if (detail?.message) {
                        const context = [];
                        if (detail.columns?.length) {
                            context.push(detail.columns.join(", "));
                        }
                        if (detail.row) {
                            context.push(`CSV row ${detail.row}`);
                        }
                        if (detail.values?.length) {
                            context.push(`values: ${detail.values.join(", ")}`);
                        }
                        message = `${detail.message}${context.length ? ` (${context.join("; ")})` : ""}`;
                    } else {
                        message = "CSV validation or prediction failed.";
                    }
                    throw new Error(message);
                }

                if (!isValidatedFile) {
                    validatedCsvFingerprint = fileFingerprint;
                    csvSubmitLabel.textContent = "Run bulk analysis";
                    csvStatus.textContent = `${data.rows_processed} customers are ready for analysis. Select “Run bulk analysis” to continue.`;
                    return;
                }

                latestCsvResults = data.results || [];

                renderCsvCharts(latestCsvResults);

                const summaryItems = [
                    ["Rows processed", data.rows_processed],
                    ["Predicted churn", data.summary.predicted_churn],
                    ["High risk", data.summary.high_risk],
                    ["Medium risk", data.summary.medium_risk],
                    ["Low risk", data.summary.low_risk]
                ];

                summaryItems.forEach(([label, value]) => {
                    const card = document.createElement("article");
                    card.className = "metric-card";

                    const heading = document.createElement("div");
                    heading.className = "metric-label";
                    heading.textContent = label;

                    const number = document.createElement("strong");
                    number.className = "metric-value";
                    number.textContent = String(value);

                    card.append(heading, number);
                    csvSummary.appendChild(card);
                });

                latestCsvResults.forEach((item) => {
                    const row = document.createElement("tr");


		const values = [
			item.customerID ?? item.row_number ?? "—",
			item.prediction,
			`${(Number(item.churn_probability) * 100).toFixed(2)}%`,
			item.risk_level,
			item.actual_Churn ?? "—",
			Array.isArray(item.retention_recommendations)
		        ? item.retention_recommendations.join(" ")
		: "No recommendations available"
			];

                    values.forEach((value) => {
                        const cell = document.createElement("td");
                        cell.textContent = String(value);
                        row.appendChild(cell);
                    });

                    csvResultsBody.appendChild(row);
                });

                csvResults.hidden = false;
                csvDownloadButton.hidden = latestCsvResults.length === 0;
                csvStatus.textContent =
                    `Successfully analyzed ${data.rows_processed} customers.`;

            } catch (error) {
                csvStatus.textContent =
                    error.message || "Unable to connect to the prediction service.";
            } finally {
                csvSubmitButton.disabled = false;
            }
        });

        csvDownloadButton.addEventListener("click", () => {
            if (!latestCsvResults.length) {
                return;
            }


		const columns = [
			"customerID",
			"row_number",
			"prediction",
			"churn_probability",
			"risk_level",
			"actual_Churn",
			"retention_recommendations"
			];


            const csvEscape = (value) => {
                const text = String(value ?? "");
                return `"${text.replace(/"/g, '""')}"`;
            };

            const header = columns.filter((column) =>
                latestCsvResults.some((row) =>
                    Object.prototype.hasOwnProperty.call(row, column)
                )
            );

            const lines = [
                header.map(csvEscape).join(","),
                ...latestCsvResults.map((row) =>

		header.map((column) => {
			const value = row[column];

			return csvEscape(
			column === "retention_recommendations" && Array.isArray(value)
			? value.join(" | ")
			: value
			);
			}).join(",")

                )
            ];

            const blob = new Blob(
                [lines.join("\r\n")],
                { type: "text/csv;charset=utf-8;" }
            );

            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = "churn_predictions.csv";
            document.body.appendChild(link);
            link.click();
            link.remove();
            URL.revokeObjectURL(url);
        });
    }
});

