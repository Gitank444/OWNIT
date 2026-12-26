import { useRoute } from "./lib/router";
import { isPublic } from "./lib/site";
import { Start } from "./screens/Start";
import { TracesScreen } from "./screens/TracesScreen";
import { Workspace } from "./screens/Workspace";

export function App() {
  const route = useRoute();
  if (route.project) return <Workspace key={route.project} id={route.project} route={route} />;
  return route.screen === "traces" && !isPublic() ? <TracesScreen /> : <Start />;
}
