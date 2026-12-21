// Observe native constraints without replacing browser validation or changing submission.
function clear(field) {
  const message = field.nextElementSibling
  if (message?.hasAttribute('data-field-error')) {
    message.remove()
    field.removeAttribute('aria-invalid')
    field.classList.remove('sales-field-invalid')
  }
}
function invalid({target:field}) {
  clear(field)
  const message = document.createElement('small')
  message.dataset.fieldError = ''
  message.setAttribute('role','alert')
  message.textContent = field.validity.valueMissing ? '请填写此项' : field.validationMessage
  field.insertAdjacentElement('afterend',message)
  field.setAttribute('aria-invalid','true')
  field.classList.add('sales-field-invalid')
  if (field.form?.querySelector(':invalid:not(fieldset)') === field) {
    requestAnimationFrame(()=>{
      if (field.isConnected && !field.validity.valid) {
        field.scrollIntoView({block:'center'})
        field.focus({preventScroll:true})
      }
    })
  }
}
function changed({target}) {
  if (target.validity?.valid) clear(target)
}
export const vFieldFeedback = {
  mounted(form) {
    form.addEventListener('invalid',invalid,true)
    form.addEventListener('input',changed)
    form.addEventListener('change',changed)
  },
  unmounted(form) {
    form.removeEventListener('invalid',invalid,true)
    form.removeEventListener('input',changed)
    form.removeEventListener('change',changed)
  }
}
