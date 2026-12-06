export default function ConsoleLoading() {
  return (
    <div className="p-6 lg:p-10 space-y-6 animate-pulse">
      <div className="h-8 w-56 rounded-lg bg-card border border-graphite" />
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="h-28 rounded-xl bg-card border border-graphite" />
        <div className="h-28 rounded-xl bg-card border border-graphite" />
        <div className="h-28 rounded-xl bg-card border border-graphite" />
      </div>
      <div className="h-64 rounded-xl bg-card border border-graphite" />
    </div>
  );
}
