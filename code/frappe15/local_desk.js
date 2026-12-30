// Frappe v15 still emits subscriptions after disable_async skips socket creation.
if (window.frappe?.boot?.disable_async && frappe.realtime) {
    const emit = frappe.realtime.emit;
    frappe.realtime.emit = function (...args) {
        if (this.socket) return emit.apply(this, args);
    };
}
