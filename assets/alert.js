// An alert's own page: open the comments right away when they are turned on.
(() => {
  const card = document.querySelector(".single-post");
  if (card && window.ScamActions && window.ScamActions.commentsOn()) window.ScamActions.toggleComments(card, true);
})();
