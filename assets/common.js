// Shared bits for every page: hide features that are not set up yet,
// and point the email signup at Buttondown.
(() => {
  const CFG = window.SCAMWATCH_CONFIG || {};
  document.querySelectorAll("[data-needs]").forEach((el) => {
    el.hidden = !CFG[el.dataset.needs];
  });
  document.querySelectorAll(".digest-form").forEach((form) => {
    if (CFG.buttondownUser) form.action = `https://buttondown.com/api/emails/embed-subscribe/${encodeURIComponent(CFG.buttondownUser)}`;
  });
  document.querySelectorAll("a.story-form-link").forEach((a) => {
    if (CFG.storyFormUrl) a.href = CFG.storyFormUrl;
  });
})();
