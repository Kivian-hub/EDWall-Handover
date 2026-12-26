const auditLaunch = (() => {
  const match = /^#audit=([0-9a-f]{32})$/.exec(location.hash);
  if (!match || location.protocol !== "file:") return null;
  const sender = window.opener;
  history.replaceState(null, "", location.href.split("#")[0]);
  window.opener = null;
  return {nonce: match[1], sender};
})();
