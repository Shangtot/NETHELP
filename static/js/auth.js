document.querySelectorAll('[data-password-toggle]').forEach(button => {
    const input = document.getElementById(button.dataset.passwordToggle);
    button.hidden = false;
    button.addEventListener('click', () => {
        const showPassword = input.type === 'password';
        input.type = showPassword ? 'text' : 'password';
        button.classList.toggle('password-shown', showPassword);
        const label = `${showPassword ? 'Hide' : 'Show'} ${button.dataset.passwordLabel}`;
        button.setAttribute('aria-label', label);
        button.title = label;
    });
});

const otpField = document.querySelector('[data-otp-field]');
if (otpField) {
    const input = otpField.querySelector('input');
    const slots = [...otpField.querySelectorAll('.otp-slots span')];

    function updateSlots() {
        const caret = Math.min(input.selectionEnd, slots.length - 1);
        slots.forEach((slot, index) => {
            slot.textContent = input.value[index] || '';
            slot.classList.toggle('otp-current', index === caret);
        });
    }

    input.addEventListener('input', () => {
        const digits = input.value.replace(/[^0-9]/g, '');
        if (digits !== input.value) {
            const caret = input.value.slice(0, input.selectionStart).replace(/[^0-9]/g, '').length;
            input.value = digits;
            input.setSelectionRange(caret, caret);
        }
        updateSlots();
    });
    input.addEventListener('paste', event => {
        event.preventDefault();
        const pasted = event.clipboardData.getData('text').replace(/[^0-9]/g, '');
        const start = pasted.length >= input.maxLength ? 0 : input.selectionStart;
        const end = pasted.length >= input.maxLength ? input.value.length : input.selectionEnd;
        const available = input.maxLength - (input.value.length - (end - start));
        input.setRangeText(pasted.slice(0, available), start, end, 'end');
        updateSlots();
    });
    ['focus', 'click', 'keyup', 'select', 'change'].forEach(event => input.addEventListener(event, updateSlots));
    updateSlots();
    otpField.classList.add('otp-boxes-ready');
}
