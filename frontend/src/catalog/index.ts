import { Catalog } from '@a2ui/web_core';
import type { ReactCatalogComponent } from '@a2ui/react';
import {
  A2uiAudioPlayer,
  A2uiCheckBox,
  A2uiChoicePicker,
  A2uiDateTimeInput,
  A2uiImage,
  A2uiSlider,
  A2uiTabs,
  A2uiVideo,
  basicCatalog,
  BASIC_FUNCTIONS,
} from '@a2ui/web_core/catalogs/basic/v1';
import { Button } from './Button';
import { Card } from './Card';
import { Column } from './Column';
import { Divider } from './Divider';
import { Icon } from './Icon';
import { List } from './List';
import { Modal } from './Modal';
import { Row } from './Row';
import { Text } from './Text';
import { TextField } from './TextField';

export { extensionsOf } from './hints';

/**
 * The basic catalog (same ID, so the agent's payloads are unchanged) rendered with HeroUI. Types
 * the SAR surface doesn't use keep the stock web components.
 */
export const heroCatalog = new Catalog<ReactCatalogComponent>(
  basicCatalog.id,
  '1.0',
  [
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
    A2uiImage,
    A2uiVideo,
    A2uiAudioPlayer,
    A2uiTabs,
    A2uiCheckBox,
    A2uiChoicePicker,
    A2uiSlider,
    A2uiDateTimeInput,
  ],
  BASIC_FUNCTIONS,
);
