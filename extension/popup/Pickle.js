const $ = id => document.getElementById(id);

let currentTab = null;
let exporting = false;
let detectionVersion = 0;

async function send(message) {
    const result = await chrome.runtime.sendMessage(message);

    if (!result?.ok) {
        throw new Error(result?.error || "Operation failed");
    }

    return result;
}

function accountName() {
    return $("pickleAccount")
        .value
        .trim()
        .toLowerCase()
        .replace(/^@/, "");
}

function updateFilename() {
    const account = accountName();

    const valid =
        /^[a-z0-9][a-z0-9_-]{0,79}$/.test(account);

    $("pickleFilename").textContent =
        currentTab && valid
            ? `${currentTab.platform}_${account}.pkl`
            : "—";

    $("pickleExport").disabled =
        !currentTab || !valid || exporting;

    $("pickleRefresh").disabled = exporting;
}

function setStatus(message, state = "normal") {
    const element = $("pickleResult");

    element.textContent = message;

    element.className =
        "mt-3 break-all rounded-lg p-3 text-xs " +
        (
            state === "error"
                ? "bg-red-500/10 text-red-500"
                : state === "success"
                    ? "bg-emerald-500/10 text-emerald-500"
                    : "bg-[var(--soft)] text-[var(--muted)]"
        );
}

async function detectTab() {
    if (exporting) return;

    const version = ++detectionVersion;

    currentTab = null;
    updateFilename();

    setStatus("Detecting active tab...");

    try {
        const result = await send({
            type: "pickle_current_tab"
        });

        if (version !== detectionVersion) return;

        currentTab = result.tab;

        $("picklePlatform").textContent =
            currentTab.platform;

        $("pickleDomain").textContent =
            currentTab.hostname;

        $("pickleOrigin").textContent =
            currentTab.origin;

        setStatus("Ready to export");

    } catch (error) {
        if (version !== detectionVersion) return;

        $("picklePlatform").textContent =
            "No website detected";

        $("pickleDomain").textContent = "—";
        $("pickleOrigin").textContent = "—";

        setStatus(error.message, "error");

    } finally {
        if (version === detectionVersion) {
            updateFilename();
        }
    }
}

async function exportTab() {
    if (!currentTab || exporting) return;

    if ($("pickleOverwrite").checked) {
        if (!confirm("Replace the existing account reference?")) {
            return;
        }
    }

    exporting = true;

    updateFilename();

    $("pickleExport").textContent = "Exporting...";
    $("pickleAccount").disabled = true;
    $("pickleOverwrite").disabled = true;

    setStatus("Saving Pickle file...");

    try {
        const result = await send({
            type: "pickle_export",
            tab_id: currentTab.tab_id,
            origin: currentTab.origin,
            account_name: accountName(),
            overwrite: $("pickleOverwrite").checked
        });

        setStatus(
            `Saved in extension storage and Downloads: ${result.file.name}`,
            "success"
        );

    } catch (error) {
        setStatus(error.message, "error");

    } finally {
        exporting = false;

        $("pickleExport").textContent = "Export as PKL";
        $("pickleAccount").disabled = false;
        $("pickleOverwrite").disabled = false;

        updateFilename();
    }
}

function panelIsVisible() {
    const panel = document.querySelector(
        '[data-panel="pickle"]'
    );

    return panel && !panel.classList.contains("hidden");
}

export function initializePickle() {
    $("pickleAccount").addEventListener(
        "input",
        updateFilename
    );

    $("pickleRefresh").addEventListener(
        "click",
        detectTab
    );

    $("pickleExport").addEventListener(
        "click",
        exportTab
    );

    document
        .querySelector('[data-tab="pickle"]')
        .addEventListener("click", detectTab);

    chrome.tabs.onActivated.addListener(() => {
        if (panelIsVisible()) {
            void detectTab();
        }
    });

    chrome.tabs.onUpdated.addListener((tabId, changes) => {
        if (
            panelIsVisible() &&
            currentTab?.tab_id === tabId &&
            changes.url
        ) {
            void detectTab();
        }
    });

    updateFilename();

    if (panelIsVisible()) {
        void detectTab();
    }
}
