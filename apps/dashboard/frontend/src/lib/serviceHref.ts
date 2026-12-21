const NOVA_SECTIONS: Record<string, string> = {
  Homework: "/homework/",
  Learning: "/learning/",
  Theology: "/theology/",
  Guitar: "/guitar/",
  Finance: "/finance/",
  Gym: "/gym/",
};

export function serviceHref(name: string, href: string) {
  return window.location.hostname === "nova.home.arpa" ? (NOVA_SECTIONS[name] ?? href) : href;
}
