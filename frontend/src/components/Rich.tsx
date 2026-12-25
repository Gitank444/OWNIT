/** Text with `names from the code` between backticks. */
export function Rich({ text }: { text: string }) {
  return <>{text.split("`").map((part, i) => (i % 2 ? <code key={i} className="break-words">{part}</code> : part))}</>;
}
