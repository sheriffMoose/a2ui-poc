import { Catalog } from '@a2ui/web_core';
import type { ReactCatalogComponent } from '@a2ui/react';
import {
  A2uiAudioPlayer,
  A2uiCheckBox,
  A2uiDateTimeInput,
  A2uiImage,
  A2uiSlider,
  A2uiVideo,
  basicCatalog,
  BASIC_FUNCTIONS,
} from '@a2ui/web_core/catalogs/basic/v1';
import { Button } from './Button';
import { Card } from './Card';
import { ChoicePicker } from './ChoicePicker';
import { Column } from './Column';
import { Divider } from './Divider';
import { Icon } from './Icon';
import { List } from './List';
import { Modal } from './Modal';
import { Row } from './Row';
import { Tabs } from './Tabs';
import { Text } from './Text';
import { TextField } from './TextField';
import './catalog.css';

export {
  Button,
  Card,
  ChoicePicker,
  Column,
  Divider,
  Icon,
  List,
  Modal,
  Row,
  Tabs,
  Text,
  TextField,
};
export { extensionsOf } from './hints';
export { SymbolIcon, symbolFor } from './icons';

export const BASIC_CATALOG_ID = basicCatalog.id;

/**
 * The basic catalog's types rendered with HeroUI. Types the SAR surface doesn't use keep the
 * stock web components (the React renderer hosts both in one catalog).
 */
export const heroImplementations: ReactCatalogComponent[] = [
  Text,
  Button,
  Card,
  Row,
  Column,
  List,
  Divider,
  Icon,
  TextField,
  Modal,
  ChoicePicker,
  Tabs,
  A2uiImage,
  A2uiVideo,
  A2uiAudioPlayer,
  A2uiCheckBox,
  A2uiSlider,
  A2uiDateTimeInput,
];

/** The basic catalog's functions (formatString, numeric, required, ...). */
export const heroFunctions = BASIC_FUNCTIONS;

/** A v1.0 catalog of the HeroUI basic components plus `extra` ones, under its own `id`. */
export const buildHeroCatalog = (id: string, extra: ReactCatalogComponent[] = []) =>
  new Catalog<ReactCatalogComponent>(id, '1.0', [...heroImplementations, ...extra], heroFunctions);

/** The basic catalog (same ID, so the agent's payloads are unchanged) rendered with HeroUI. */
export const heroCatalog = buildHeroCatalog(BASIC_CATALOG_ID);
