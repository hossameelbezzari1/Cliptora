const STORAGE_KEY = "pickleExports";
const MAX_STORED_EXPORTS = 100;

function pickleString(value) {
    const text = String(value);

    if (!/^[\x20-\x7e]*$/.test(text) || text.includes("\\")) {
        throw new Error("Pickle reference contains unsupported text");
    }

    return `V${text}\n`;
}

export function encodePickle(data) {
    let source = "(d";

    for (const [key, value] of Object.entries(data)) {
        source += pickleString(key);

        if (value === null) {
            source += "N";
        } else if (typeof value === "boolean") {
            source += value ? "I01\n" : "I00\n";
        } else if (Number.isSafeInteger(value)) {
            source += `I${value}\n`;
        } else if (typeof value === "string") {
            source += pickleString(value);
        } else {
            throw new Error("Unsupported Pickle reference value");
        }

        source += "s";
    }

    source += ".";

    return new TextEncoder().encode(source);
}

function bytesToBase64(bytes) {
    let binary = "";

    for (const byte of bytes) {
        binary += String.fromCharCode(byte);
    }

    return btoa(binary);
}

export class PickleManager {
    constructor(bridge) {
        this.bridge = bridge;
        this.pending = new Map();
    }

    normalizeName(value) {
        const name = String(value || "")
            .trim()
            .toLowerCase()
            .replace(/^@/, "");

        if (!/^[a-z0-9][a-z0-9_-]{0,79}$/.test(name)) {
            throw new Error("Invalid account or platform name");
        }

        return name;
    }

    async currentTab() {
        const [tab] = await chrome.tabs.query({
            active: true,
            lastFocusedWindow: true
        });

        if (!Number.isInteger(tab?.id) || !tab.url) {
            throw new Error("No active browser tab");
        }

        if (tab.incognito) {
            throw new Error("Private tabs cannot be exported");
        }

        const url = new URL(tab.url);

        if (
            !["http:", "https:"].includes(url.protocol) ||
            url.username ||
            url.password
        ) {
            throw new Error("Unsupported browser page");
        }

        const hostname = url.hostname.toLowerCase();

        const platform = this.normalizeName(
            hostname
                .replace(/^www\./, "")
                .replace(/\.(com|net|org|ma|io|fr)$/, "")
                .replace(/[^a-z0-9_-]/g, "_")
        );

        return {
            tab_id: tab.id,
            platform,
            hostname,
            origin: url.origin
        };
    }

    async export(message) {
        const tab = await this.currentTab();

        if (
            tab.tab_id !== message.tab_id ||
            tab.origin !== message.origin
        ) {
            throw new Error(
                "Active tab changed. Refresh before exporting."
            );
        }

        const account = this.normalizeName(message.account_name);

        const exportedAt = new Date().toISOString();
        const filename = `${tab.platform}_${account}.pkl`;
        const downloadPath = `CLIPTORA/pickle/${filename}`;
        const requestId = crypto.randomUUID();
        const stored = await chrome.storage.local.get([
            STORAGE_KEY,
            "connectionId"
        ]);

        const exports = (
            stored[STORAGE_KEY] &&
            typeof stored[STORAGE_KEY] === "object" &&
            !Array.isArray(stored[STORAGE_KEY])
        ) ? { ...stored[STORAGE_KEY] } : {};

        const previous = exports[filename];

        if (previous && message.overwrite !== true) {
            throw new Error(
                "File already exists. Enable overwrite to replace it."
            );
        }

        const data = {
            version: 1,
            kind: "browser_account_reference",
            platform: tab.platform,
            account_name: account,
            hostname: tab.hostname,
            origin: tab.origin,
            connection_id: String(stored.connectionId || ""),
            connection_method: "browser_extension",
            exported_at: exportedAt
        };

        const contentBase64 = bytesToBase64(encodePickle(data));

        exports[filename] = {
            filename,
            data,
            content_base64: contentBase64,
            saved_at: exportedAt,
            download_path: downloadPath,
            backend_sync: "offline"
        };

        const ordered = Object.entries(exports)
            .sort((left, right) => (
                String(right[1]?.saved_at || "")
                    .localeCompare(String(left[1]?.saved_at || ""))
            ))
            .slice(0, MAX_STORED_EXPORTS);

        const boundedExports = Object.fromEntries(ordered);

        await chrome.storage.local.set({
            [STORAGE_KEY]: boundedExports
        });

        let downloadId;

        try {
            downloadId = await chrome.downloads.download({
                url: `data:application/octet-stream;base64,${contentBase64}`,
                filename: downloadPath,
                saveAs: false,
                conflictAction: message.overwrite === true
                    ? "overwrite"
                    : "uniquify"
            });
        } catch (error) {
            if (previous) {
                boundedExports[filename] = previous;
            } else {
                delete boundedExports[filename];
            }

            await chrome.storage.local.set({
                [STORAGE_KEY]: boundedExports
            });

            throw new Error(
                `Unable to save the download: ${error.message || error}`
            );
        }

        boundedExports[filename].download_id = downloadId;

        const payload = {
            type: "pickle_export",
            request_id: requestId,
            platform: tab.platform,
            account_name: account,
            origin: tab.origin,
            overwrite: message.overwrite === true
        };

        if (this.bridge.send(payload)) {
            boundedExports[filename].backend_sync = "pending";

            const timer = setTimeout(() => {
                this.pending.delete(requestId);
                void this.updateBackendStatus(filename, {
                    backend_sync: "timeout",
                    backend_error: "Backend synchronization timed out"
                });
            }, 15000);

            this.pending.set(requestId, {
                filename,
                timer
            });
        }

        await chrome.storage.local.set({
            [STORAGE_KEY]: boundedExports
        });

        return {
            ok: true,
            file: {
                name: filename,
                path: `chrome.storage.local/${STORAGE_KEY}/${filename}`,
                download_path: `Downloads/${downloadPath}`
            },
            download_id: downloadId,
            backend_sync: boundedExports[filename].backend_sync
        };
    }

    async updateBackendStatus(filename, updates) {
        const stored = await chrome.storage.local.get([STORAGE_KEY]);
        const exports = stored[STORAGE_KEY];

        if (!exports?.[filename]) return;

        await chrome.storage.local.set({
            [STORAGE_KEY]: {
                ...exports,
                [filename]: {
                    ...exports[filename],
                    ...updates
                }
            }
        });
    }

    async handleResult(message) {
        const request = this.pending.get(message.request_id);

        if (!request) return;

        clearTimeout(request.timer);
        this.pending.delete(message.request_id);

        await this.updateBackendStatus(request.filename, message.ok
            ? {
                backend_sync: "synced",
                backend_error: "",
                backend_file: message.file || null
            }
            : {
                backend_sync: "failed",
                backend_error: message.error || "Backend export failed"
            });
    }
}
