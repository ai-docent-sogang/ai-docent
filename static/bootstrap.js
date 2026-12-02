// Install the form guard before loading the application module graph.
(() => {
  const form = document.getElementById('onboarding-form');
  const note = document.createElement('p');
  note.setAttribute('role', 'alert');
  note.textContent = 'Preparing your guide…';
  form.appendChild(note);
  let ready = false;
  form.addEventListener('submit', event => {
    if (ready) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    note.hidden = false;
  }, true);
  import('/static/app.js').then(() => {
    ready = true;
    note.hidden = true;
  }).catch(error => {
    note.textContent = 'The guide could not load. Restart the updated server, then press Ctrl+Shift+R. ' + error.message;
    console.error('AIVY startup failed:', error);
  });
})();
