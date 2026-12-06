import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { OsState } from "../types";
import { desktop } from "../lib/desktop";
import type { NewWorkspaceRun } from "../lib/desktop";
import { NewWorkspaceDialog } from "../components/FirstRun";
import { opensByItself } from "../lib/firstRun";
import { HomePage } from "../pages/HomePage";
import { ProjectsPage } from "../pages/ProjectsPage";
import { WorkspacePage } from "../pages/WorkspacePage";
import { PluginScreen } from "../pages/PluginScreen";
import { PluginsPage } from "../pages/PluginsPage";
import { SettingsPage } from "../pages/SettingsPage";
import { pluginIcon, usePlugins } from "../plugins/registry";
import { useLayoutState } from "./layoutState";
import type { Screen } from "./layoutState";
import { Sidebar } from "./Sidebar";
import { ToastProvider } from "./Toast";

/**
 * The application layout chosen on 2026-11-21 (mockup C, "document first";
 * HANDOFF.md Decisions, "Layout"): left navigation, and one page at a time
 * on the right. It replaces the desktop-OS shell in src/desktop/, which is
 * still in the repository but no longer used.
 *
 * A plugin's left-navigation pages (Paper wiki, and Skills since step 2.5)
 * come from the plugin registry (src/plugins/registry.ts), each a
 * PluginScreen.
 *
 * A page stays mounted (hidden) once it has been opened, so leaving and
 * coming back keeps a conversation's draft and selected session, a running
 * turn's polling, the Paper Wiki viewer where it was, and an open skill's
 * details on Skills — as the old windows did when they stood side by side.
 */
export function Shell({ state }: { state: OsState }) {
  const { plugins, pages } = usePlugins();
  const navPages = pages.filter((p) => p.slot === "nav");
  const [layout, setLayout] = useLayoutState(
    navPages.map((p) => p.key),
    pages.filter((p) => p.slot === "project").map((p) => p.key),
  );
  const [visited, setVisited] = useState<Set<Screen>>(() => new Set([layout.screen]));
  const mainRef = useRef<HTMLElement | null>(null);
  const focusTitle = useRef(false);

  const openProject = state.projects.find((p) => p.name === layout.project) ?? null;
  // A remembered project can be gone (renamed or removed): show the project list instead.
  const screen: Screen = layout.screen === "workspace" && openProject === null ? "projects" : layout.screen;

  /** Go to a page. `focus` moves the keyboard focus to its title (used when the click came from inside a page). */
  const navigate = useCallback(
    (next: Screen, project?: string, focus = false) => {
      // Another project opens on its default tab, Overview; the same project keeps its tab.
      setLayout(
        project === undefined || project === layout.project ? { screen: next } : { screen: next, project, tab: "overview" },
      );
      setVisited((prev) => (prev.has(next) ? prev : new Set(prev).add(next)));
      focusTitle.current = focus;
    },
    [setLayout, layout.project],
  );

  // The desktop client's menus: Help → System and Prerequisites opens Settings; File → New Workspace… opens New
  // workspace as a dialog over this workspace (design §6 S3).
  const [newWorkspaceOpen, setNewWorkspaceOpen] = useState(false);
  /** The run's record the dialog is handed when it opens by itself after a load (below); null when a person opens it. */
  const [handedRun, setHandedRun] = useState<NewWorkspaceRun | null>(null);
  // While the dialog is open the page behind it is inert: no click or key reaches it, even after a click on the backdrop.
  const behind = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    behind.current?.toggleAttribute("inert", newWorkspaceOpen);
  }, [newWorkspaceOpen]);
  useEffect(
    () =>
      desktop?.onCommand((command) => {
        if (command === "open-system") navigate("settings");
        if (command === "new-workspace") {
          setHandedRun(null); // opened by a person: the form asks for itself (a dialog already open keeps its own)
          setNewWorkspaceOpen(true);
        }
      }),
    [navigate],
  );
  // After a load, New workspace's dialog opens by itself when a run is going, or ended in a failure no page has been
  // given. It is handed this answer and shows it from its first draw, so the one ask that gives a failure is the one
  // drawn; a dialog a person opened first keeps what it has (the record is read only when the dialog opens).
  useEffect(() => {
    void desktop?.newWorkspaceRun().then((run) => {
      if (!opensByItself(run)) return;
      setHandedRun(run);
      setNewWorkspaceOpen(true);
    });
  }, []);

  useEffect(() => {
    if (!focusTitle.current) return;
    focusTitle.current = false;
    mainRef.current?.querySelector<HTMLElement>(`[data-screen="${screen}"] [data-page-title]`)?.focus();
  }, [screen, layout.project]);

  const mounted = (id: Screen) => visited.has(id) || id === screen;
  const openFromPage = (name: string) => navigate("workspace", name, true);

  return (
    <ToastProvider>
      <div
        ref={behind}
        className="grid h-screen overflow-hidden transition-[grid-template-columns] duration-200"
        style={{ gridTemplateColumns: `${layout.sidebarCollapsed ? "var(--sbw-collapsed)" : "var(--sbw)"} minmax(0, 1fr)` }}
      >
        <Sidebar
          meta={state.meta}
          policy={state.policy}
          screen={screen}
          openProject={openProject?.name ?? null}
          projects={state.projects.map((p) => p.name)}
          pluginItems={navPages.map((p) => ({ screen: p.key, label: p.title, icon: pluginIcon(p.plugin) }))}
          collapsed={layout.sidebarCollapsed}
          onNavigate={(next, project) => navigate(next, project)}
          onToggleCollapsed={() => setLayout({ sidebarCollapsed: !layout.sidebarCollapsed })}
        />

        <main ref={mainRef} className="relative min-h-0 min-w-0 overflow-hidden">
          {mounted("home") && (
            <Page id="home" label="Home" screen={screen}>
              <HomePage
                state={state}
                conversationOpen={layout.homeConversationOpen}
                onConversationOpenChange={(open) => setLayout({ homeConversationOpen: open })}
                onOpenProject={openFromPage}
              />
            </Page>
          )}
          {mounted("projects") && (
            <Page id="projects" label="Projects" screen={screen}>
              <ProjectsPage state={state} onOpenProject={openFromPage} />
            </Page>
          )}
          {mounted("workspace") && openProject !== null && (
            <Page id="workspace" label={`Project ${openProject.name}`} screen={screen} fill>
              <WorkspacePage
                key={openProject.name}
                state={state}
                project={openProject}
                tab={layout.tab}
                onTab={(tab) => setLayout({ tab })}
                conversationCollapsed={layout.conversationCollapsed}
                onConversationCollapsed={(collapsed) => setLayout({ conversationCollapsed: collapsed })}
                onBack={() => navigate("projects", undefined, true)}
                visible={screen === "workspace"}
              />
            </Page>
          )}
          {navPages.map((page) => {
            const plugin = plugins.find((p) => p.id === page.plugin);
            return (
              mounted(page.key) &&
              plugin !== undefined && (
                <Page key={page.key} id={page.key} label={page.title} screen={screen} fill>
                  <PluginScreen page={page} plugin={plugin} />
                </Page>
              )
            );
          })}
          {mounted("plugins") && (
            <Page id="plugins" label="Plugins" screen={screen}>
              <PluginsPage />
            </Page>
          )}
          {mounted("settings") && (
            <Page id="settings" label="Settings" screen={screen}>
              <SettingsPage />
            </Page>
          )}
        </main>
      </div>
      {newWorkspaceOpen && (
        <NewWorkspaceDialog
          run={handedRun}
          onClose={() => {
            setNewWorkspaceOpen(false);
            setHandedRun(null);
          }}
        />
      )}
    </ToastProvider>
  );
}

/**
 * One page of the layout: hidden, not unmounted, while another page shows.
 * `fill` pages scroll inside themselves. A scrolling page can take focus, so
 * the arrow keys scroll it (as the old windows' content areas did).
 */
function Page({ id, label, screen, fill = false, children }: { id: Screen; label: string; screen: Screen; fill?: boolean; children: ReactNode }) {
  return (
    <section
      data-screen={id}
      aria-label={label}
      hidden={screen !== id}
      tabIndex={fill ? undefined : 0}
      className={"absolute inset-0 focus-visible:outline-offset-[-2px] " + (fill ? "overflow-hidden" : "overflow-y-auto")}
    >
      {children}
    </section>
  );
}
