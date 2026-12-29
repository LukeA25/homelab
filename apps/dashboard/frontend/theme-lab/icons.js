const line = d => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const ICON = {
  home: line("M3 11 12 3l9 8M5 9.5V21h14V9.5M10 21v-6h4v6"), apps: line("M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"),
  finance: line("M3 7h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 7V6a2 2 0 0 1 2-2h11v3M16.5 13.5h.01"), homework: line("M4 4h11l5 5v11H4zM15 4v5h5M8 13h8M8 17h5"),
  gym: line("M2 12h2M20 12h2M7 12h10M4 9v6M7 6v12M17 6v12M20 9v6"), learning: line("M2 9l10-5 10 5-10 5zM6 11.5V17c3 2.6 9 2.6 12 0v-5.500M22 9v6"),
  guitar: line("M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0"), theology: line("M12 7v14M3 5h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5v13h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3H3z"),
  internships: line("M3 8h18v12H3zM8 8V4h8v4M3 13h18"), jellyfin: line("M4 5h16v12H4zM10 8.500v5l4-2.500zM8 21h8"), rooms: line("M9 18h6M10 21h4M12 3a6 6 0 0 0-3.500 10.900V15h7v-1.100A6 6 0 0 0 12 3"),
  system: line("M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01"), go: line("M9 6l6 6-6 6"), left: line("M15 6l-6 6 6 6"), close: line("M6 6l12 12M18 6 6 18"), cloud: line("M7 18a4.500 4.500 0 0 1-.5-9A6 6 0 0 1 18 8.500 4.800 4.800 0 0 1 17.500 18z"),
  saint: line("M12 3v18M7 8h10"), mail: line("M3 6h18v12H3zM3 7l9 7 9-7"), map: line("M12 21s7-6 7-11a7 7 0 1 0-14 0c0 5 7 11 7 11M12 12.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5"), clock: line("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M12 7v5l3 2"),
};
