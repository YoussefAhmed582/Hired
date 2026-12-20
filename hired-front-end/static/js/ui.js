/* Shared UI feedback helper (MR-08).
   Replaces the blocking window.alert() calls with a non-blocking toast that is
   announced to assistive technology and never blocks the page. */
(function () {
    'use strict';

    var HOST_ID = 'ui-toast-host';

    function getHost() {
        var host = document.getElementById(HOST_ID);
        if (!host) {
            host = document.createElement('div');
            host.id = HOST_ID;
            host.className = 'ui-toast-host';
            document.body.appendChild(host);
        }
        return host;
    }

    /**
     * Show a short message in the corner of the screen.
     * @param {string} message  text to show
     * @param {string} type     'success' | 'error' | 'info'
     * @param {number} timeout  milliseconds before it disappears (0 = stay)
     */
    function showToast(message, type, timeout) {
        if (!message) return;
        type = type || 'error';
        timeout = timeout === undefined ? 5000 : timeout;

        var toast = document.createElement('div');
        toast.className = 'ui-toast ui-toast-' + type;
        toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
        toast.setAttribute('aria-live', type === 'error' ? 'assertive' : 'polite');

        var text = document.createElement('span');
        text.className = 'ui-toast-text';
        text.textContent = message;
        toast.appendChild(text);

        var close = document.createElement('button');
        close.type = 'button';
        close.className = 'ui-toast-close';
        close.setAttribute('aria-label', 'Dismiss message');
        close.innerHTML = '&times;';
        close.addEventListener('click', function () { remove(); });
        toast.appendChild(close);

        getHost().appendChild(toast);

        var timer = null;
        function remove() {
            if (timer) clearTimeout(timer);
            if (toast.parentNode) toast.parentNode.removeChild(toast);
        }
        if (timeout > 0) timer = setTimeout(remove, timeout);
        return remove;
    }

    window.showToast = showToast;
})();
