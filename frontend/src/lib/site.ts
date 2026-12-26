/** True on the public website. The server marks its page, so the right texts show from the start. */
export const isPublic = () => document.documentElement.hasAttribute("data-public");
