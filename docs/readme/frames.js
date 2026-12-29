const { page, out, film } = FRAMES
const ids = ["banner", "social", "files", "snippets", "clipboard", "agents", "pulls", "screenshots", ...Array.from({ length: film }, (_, i) => `film-${i}`)]
for (const look of ["dark", "light"]) {
  await withTab(`${page}?look=${look}&film=${film}`, async p => {
    await p.setViewportSize({ width: 1920, height: 1080 })
    await p.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map(i => i.decode())) })
    for (const id of ids) await p.locator(`#${id}`).screenshot({ path: `${out}/${look}-${id}.png` })
  })
}
return ids.length * 2
