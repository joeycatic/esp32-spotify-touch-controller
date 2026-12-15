const byId = (id) => document.getElementById(id);
const status = byId("release-status");

async function showRelease() {
  const response = await fetch("./release.json", { cache: "no-cache" });
  if (!response.ok) throw new Error("Release metadata unavailable");
  const release = await response.json();
  byId("release-link").href = release.details || release.releases;
  if (!release.version) {
    status.textContent = "No prebuilt firmware has been published yet.";
    return;
  }
  status.textContent = `${release.version} · UNVERIFIED ON HARDWARE`;
  byId("firmware-download").href = release.firmware;
  byId("esptool-download").href = release.esptool;
  byId("esptool-download").textContent = `Espressif’s standalone esptool ${release.esptoolVersion}`;

  const platform = byId("platform");
  release.commands.forEach((command, index) => {
    platform.add(new Option(command.platform, String(index)));
  });
  function showCommands() {
    const command = release.commands[platform.selectedIndex];
    byId("fresh-command").textContent = command.fresh;
    byId("update-command").textContent = command.update;
    byId("updater-download").href = command.updater;
  }
  platform.addEventListener("change", showCommands);
  showCommands();
  byId("commands").hidden = false;

  if (window.isSecureContext && "serial" in navigator) {
    try {
      await import("./vendor/install-button.js");
      const installer = byId("installer");
      const acknowledgement = byId("fresh-ack");
      installer.setAttribute("manifest", release.manifest);
      acknowledgement.checked = false;
      acknowledgement.addEventListener("change", () => {
        installer.hidden = !acknowledgement.checked;
      });
      byId("fresh-gate").hidden = false;
    } catch {
      byId("browser-message").textContent = "The browser installer could not load. Use the fresh-install terminal command below.";
      byId("browser-message").hidden = false;
    }
  } else {
    byId("browser-message").hidden = false;
  }
}

showRelease().catch(() => {
  status.textContent = "The firmware release could not load. Check the Releases link above.";
});
