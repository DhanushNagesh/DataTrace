// Inlined in <head> so it runs before first paint: a stored choice never flashes the wrong palette.
// Lives outside the client component because a server component importing a plain value from a
// "use client" module gets a client reference, not the string.
export const THEME_SCRIPT = `try{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;
