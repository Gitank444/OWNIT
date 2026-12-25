import { MotionConfig } from "motion/react";
import { useRoute } from "./lib/router";
import { Start } from "./screens/Start";
import { TracesScreen } from "./screens/TracesScreen";
import { Workspace } from "./screens/Workspace";

export function App() {
  const route = useRoute();
  return (
    <MotionConfig reducedMotion="user">
      {route.project ? <Workspace key={route.project} id={route.project} route={route} /> : route.screen === "traces" ? <TracesScreen /> : <Start />}
    </MotionConfig>
  );
}
