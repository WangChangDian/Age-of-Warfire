type Hider = () => void

let activeHider: Hider | null = null

export function activateTermHelp(hider: Hider): void {
  const previous = activeHider
  if (previous && previous !== hider) previous()
  activeHider = hider
}

export function deactivateTermHelp(hider: Hider): void {
  if (activeHider === hider) activeHider = null
}
