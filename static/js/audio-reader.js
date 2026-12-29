// The button in the form of an episode that reads the size and the duration of the audio file from
// its link. The server does the work (school/admin.py). Without this script both are typed by hand.
"use strict";

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-read-audio]");
  if (!button || button.disabled) return;
  const form = button.closest("form");
  const status = button.parentElement.querySelector("[role=status]");
  const url = form.elements.audio_url.value;
  button.disabled = true;
  status.textContent = button.dataset.working;
  try {
    const response = await fetch(button.dataset.readAudio, {
      method: "POST",
      body: new URLSearchParams({ url, csrfmiddlewaretoken: form.elements.csrfmiddlewaretoken.value }),
    });
    // After a logout, the answer is the login page and not JSON.
    const answer = await response.json();
    // The link can change while the file is read.
    if (form.elements.audio_url.value !== url) {
      status.textContent = "";
      return;
    }
    for (const name of ["file_size", "duration"]) {
      if (name in answer) form.elements[name].value = answer[name];
    }
    status.textContent = answer.message;
  } catch {
    status.textContent = button.dataset.failed;
  } finally {
    button.disabled = false;
  }
});
