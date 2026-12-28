export function SyntheticWarning({ symbols }: { symbols?: string[] }) {
  if (!symbols?.length) return null;
  return (
    <div role="alert" className="mb-4 rounded-md border border-rose bg-rose/10 px-4 py-3 text-sm font-medium text-rose">
      Made-up price data: no market history could be fetched for {symbols.join(", ")}. These results are a demo and do
      not describe a real security. Check the ticker or try again later.
    </div>
  );
}
