let entry: Record<string, string | undefined> = {};

export function captureLaunch(query: Record<string, string | undefined>) {
  if (query.invite || query.scene || query.order) entry = query;
}

export function consumeLaunch() {
  const query = entry;
  entry = {};
  return query;
}
