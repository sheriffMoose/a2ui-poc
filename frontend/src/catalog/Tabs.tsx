import { Tabs as HeroTabs } from '@heroui/react';
import { createComponentImplementation } from '@a2ui/react';
import { TabsApi } from '@a2ui/web_core/catalogs/basic/v1';
import { type ChildRef, renderChild, weightStyle } from './hints';

/** HeroUI Tabs; each tab's panel is its child. Panels sit in a container query (catalog.css). */
export const Tabs = createComponentImplementation(TabsApi, ({ props, buildChild }) => (
  <HeroTabs style={weightStyle(props.weight)} className="w-full">
    <HeroTabs.ListContainer>
      <HeroTabs.List aria-label="Views">
        {props.tabs.map((t, i) => (
          <HeroTabs.Tab key={i} id={String(i)}>
            {t.title}
            <HeroTabs.Indicator />
          </HeroTabs.Tab>
        ))}
      </HeroTabs.List>
    </HeroTabs.ListContainer>
    {props.tabs.map((t, i) => (
      <HeroTabs.Panel key={i} id={String(i)} className="a2-tab-panel pt-3">
        {renderChild(buildChild, t.child as ChildRef)}
      </HeroTabs.Panel>
    ))}
  </HeroTabs>
));
