import { createContext, useContext } from "react";
import type { Summary } from "./api";

export interface ProjectContext { summary: Summary; reload: () => void }
export const Project = createContext<ProjectContext | null>(null);

export function useProject(): ProjectContext {
  const value = useContext(Project);
  if (!value) throw new Error("useProject needs a loaded project");
  return value;
}
