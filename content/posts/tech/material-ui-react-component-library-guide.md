---
title: "Material UI：Google Material Design React 组件库完全指南"
date: "2026-04-06T20:09:00+08:00"
slug: "material-ui-react-component-library-guide"
github_repo: "mui/material-ui"
source_key: "gh:mui/material-ui"
description: "介绍 Material UI React 组件库：项目定位、安装配置、主题定制、组件实战，以及 v6、v7、v9 三轮大版本的迁移要点与升级路径。"
draft: false
categories: ["技术笔记"]
topics: ["open-source-ai-tools"]
tags: ["React"]
---

## 学习目标

读完本文，你应该能够：

- 说清 Material UI 的定位，以及它与 MUI X、Base UI、Joy UI 在同一生态里的分工
- 在一个 React 项目里装好 Material UI，配好字体和图标，渲染出第一个页面
- 用 `createTheme` 和 `sx` 改颜色、间距、圆角，做出符合自家设计的主题，并在明暗两套模式间切换
- 判断手头项目该停在 v7 还是升到 v9，按官方迁移指南和 codemod 走完升级
- 遇到包体积问题时，知道从导入方式和样式引擎两头入手

## 快速信息卡

| 指标 | 数值 |
|------|------|
| 仓库 | [mui/material-ui](https://github.com/mui/material-ui) |
| Stars | 99,130 |
| Forks | 32,507 |
| 贡献者 | 3,485（含匿名贡献） |
| 许可证 | MIT |
| 语言构成 | JavaScript 56.4% / TypeScript 43.4% |
| 最新稳定版 | 9.4.0（2026-08-27 发布） |
| v7 系列最新 | 7.3.11 |
| npm 周下载 | 约 1,250 万 |

数据截至 2026-10-05，来源为 GitHub API 与 npm registry。这个项目的版本号有个特殊之处：v8 被跳过了，v9 直接与 MUI X 对齐，后文升级一节会展开。

## 目录

- [快速信息卡](#快速信息卡)
- [1. 项目概述](#1-项目概述)
- [2. 核心特性](#2-核心特性)
- [3. 安装与快速上手](#3-安装与快速上手)
- [4. 主题定制](#4-主题定制)
- [5. 组件实战](#5-组件实战)
- [6. 样式进阶](#6-样式进阶)
- [7. 性能与包体积](#7-性能与包体积)
- [8. 版本升级](#8-版本升级)
- [9. 与同类组件库对比](#9-与同类组件库对比)
- [FAQ](#faq)
- [自测题](#自测题)
- [进阶路径](#进阶路径)

---

## 1. 项目概述

### 1.1 是什么

Material UI 是 React 生态里实现 Google Material Design 的组件库，从 2014 年做到现在，超过十年、三千多名贡献者持续打磨。它的 README 里有一句自我定位："被世界一流的产品团队信任，因为经过十余年开发和数千名开源贡献者的实战检验"。对使用者来说，这句话背后的实际含义是：组件行为稳定、边界情况覆盖充分，遇到问题时能搜到大量前人踩坑记录。

### 1.2 技术构成

仓库语言构成是 JavaScript 56.4%、TypeScript 43.4%。组件的实现代码以 JavaScript 编写（如 `Button.js`），类型定义单独维护在 `.d.ts` 和 `.ts` 文件里。所以准确的说法是"类型定义完整、开箱即得完整的类型提示"，而不是"完全用 TypeScript 开发"。

### 1.3 MUI 生态

Material UI 不是孤立的产品，它所在的 MUI 生态里各产品分工明确：

| 产品 | 说明 |
|------|------|
| **Material UI**（`@mui/material`） | 本文主角，Material Design 的 React 实现 |
| **MUI X**（`@mui/x-*`） | 高级组件：Data Grid、Date Pickers、Charts、Tree View，独立收费线，版本号独立演进 |
| **Base UI**（`@base-ui-components/react`） | 无样式的底层组件，已独立为 [mui/base-ui](https://github.com/mui/base-ui) 项目，适合想完全掌控设计的团队 |
| **Joy UI**（`@mui/joy`） | 另一套设计语言的组件，最新版仍是 beta（5.0.0-beta.52，2025 年 3 月后未再发版），未随 Material UI v9 发布 |
| **MUI System**（`@mui/system`） | `sx` 属性等底层样式工具，随 Material UI 同版本升级 |

注意 MUI X 不跟随 Material UI 的版本号：升级 Material UI 到 v9 时，`@mui/x-data-grid` 这类包不需要动，反过来也一样。v9 之前两者版本号长期错位，v9 起官方刻意把两者的 major 对齐，减少协调成本。

---

## 2. 核心特性

### 2.1 组件体系

| 类别 | 组件 |
|------|------|
| 布局 | Box、Container、Grid、Stack、Divider |
| 导航 | AppBar、Drawer、Menu、Tabs、Breadcrumbs |
| 输入 | Button、TextField、Select、Checkbox、Radio、Switch |
| 反馈 | Alert、Snackbar、Dialog、Progress、Chip |
| 数据展示 | Table、Card、List、Avatar、Tooltip |
| 浮层 | Modal、Popover、Popper、Backdrop |

日常界面需要的积木基本齐了。Data Grid、日期范围选择这类重交互组件不在其中，那是 MUI X 的地盘。

### 2.2 TypeScript 支持

每个组件都带完整的类型定义。扩展组件 props 时可以直接复用官方类型：

```tsx
import Button, { ButtonProps } from '@mui/material/Button';

type DashboardButtonProps = ButtonProps & {
  href?: string;
};

function DashboardButton({ href, ...props }: DashboardButtonProps) {
  return href ? <Button component="a" href={href} {...props} /> : <Button {...props} />;
}
```

### 2.3 样式引擎：Emotion 与 Pigment CSS

Material UI 默认用 [Emotion](https://emotion.sh/) 做 CSS-in-JS，样式跟着组件走，`styled` 和 `sx` 两套写法都基于它：

```tsx
import { styled } from '@mui/material/styles';

const StyledButton = styled(Button)(({ theme }) => ({
  backgroundColor: theme.palette.primary.main,
  '&:hover': {
    backgroundColor: theme.palette.primary.dark,
  },
}));
```

为什么默认是 Emotion？因为运行时 CSS-in-JS 支持主题注入、样式覆盖这些组件库刚需，而 Material UI 的主题系统深度依赖它。代价是运行时开销和 React Server Component 兼容问题。

v6 起官方给出了另一条路：[Pigment CSS](https://mui.com/material-ui/migration/migrating-to-pigment-css/)，一个零运行时样式引擎，在构建阶段把样式提取成静态 CSS，从而兼容 RSC 并显著减小打包体积。v6 中它是可选项，官方明确说未来大版本可能将其设为默认。如果项目在意首屏体积或正在上 RSC，值得跟进这条线。

### 2.4 主题系统

`createTheme` 生成的主题对象经 `ThemeProvider` 注入，所有组件从主题取色、取间距、取字体。定制入口集中在一处：

```tsx
import { createTheme, ThemeProvider } from '@mui/material/styles';

const theme = createTheme({
  palette: {
    primary: { main: '#1976d2' },
    secondary: { main: '#dc004e' },
  },
  typography: {
    fontFamily: '"Roboto", "Helvetica", "Arial", sans-serif',
  },
  spacing: 8, // 间距基线 8px，sx 里写 p: 2 即 16px
});

export default function App() {
  return (
    <ThemeProvider theme={theme}>
      <Button>Hello Material UI</Button>
    </ThemeProvider>
  );
}
```

### 2.5 组件变体

变体（variant）是组件的预定义形态，切换一个 prop 就能换外观，不必另写样式：

```tsx
// Button 有三种变体
<Button variant="text">Text</Button>
<Button variant="contained">Contained</Button>
<Button variant="outlined">Outlined</Button>

// TextField 有三种
<TextField variant="outlined" />
<TextField variant="filled" />
<TextField variant="standard" />
```

### 2.6 RTL 布局

对阿拉伯语、希伯来语界面，主题里声明方向，同时在文档根元素上设置 `dir`，两者缺一不可：

```tsx
const theme = createTheme({ direction: 'rtl' });

// <html dir="rtl"> 或应用根节点上设置 <div dir="rtl">
```

---

## 3. 安装与快速上手

### 3.1 安装

```bash
# npm
npm install @mui/material @emotion/react @emotion/styled

# yarn
yarn add @mui/material @emotion/react @emotion/styled

# pnpm
pnpm add @mui/material @emotion/react @emotion/styled
```

`@mui/material` 之外的两个 Emotion 包是 peer 依赖，v9 要求 `@emotion/react` 至少 11.5.0，不装会直接报错。

### 3.2 字体

Material UI 默认字体是 Roboto，官方推荐用 Fontsource 本地安装（300/400/500/700 四个字重是默认排版配置实际用到的）：

```bash
npm install @fontsource/roboto
```

```tsx
import '@fontsource/roboto/300.css';
import '@fontsource/roboto/400.css';
import '@fontsource/roboto/500.css';
import '@fontsource/roboto/700.css';
```

不想引入依赖的话，Google Fonts CDN 也可以：

```html
<link
  rel="stylesheet"
  href="https://fonts.googleapis.com/css?family=Roboto:300,400,500,700&display=swap"
/>
```

### 3.3 图标

图标是独立的包：

```bash
npm install @mui/icons-material
```

### 3.4 最小示例

```tsx
import * as React from 'react';
import Button from '@mui/material/Button';

export default function App() {
  return (
    <Button variant="contained" color="primary">
      Hello Material UI
    </Button>
  );
}
```

---

## 4. 主题定制

### 4.1 创建主题

调色板、字体、间距、圆角都在 `createTheme` 里配：

```tsx
import { createTheme } from '@mui/material/styles';

const theme = createTheme({
  palette: {
    mode: 'dark',
    primary: {
      main: '#90caf9',
      light: '#e3f2fd',
      dark: '#42a5f5',
    },
    secondary: {
      main: '#ce93d8',
    },
    error: { main: '#f44336' },
    warning: { main: '#ff9800' },
    info: { main: '#2196f3' },
    success: { main: '#4caf50' },
  },
  typography: {
    fontFamily: '"Inter", "Roboto", sans-serif',
    h1: { fontSize: '2.5rem', fontWeight: 600 },
    h2: { fontSize: '2rem', fontWeight: 600 },
  },
  spacing: 8,
  shape: {
    borderRadius: 8,
  },
});
```

只给 `main` 一个色值时，`light`、`dark` 会按官方算法自动生成，需要精确控制时再手动指定。阴影层级（`shadows`）接受完整的 25 级数组，直接替换默认值——只想改一两级的话，用 `components` 覆盖单个组件更实际。

### 4.2 主题嵌套

`ThemeProvider` 可以嵌套，子树内的组件用内层主题：

```tsx
<ThemeProvider theme={lightTheme}>
  <Button>Light Button</Button>
  <ThemeProvider theme={darkTheme}>
    <Button>Dark Button (nested)</Button>
  </ThemeProvider>
</ThemeProvider>
```

这个特性适合局部深色区块（比如页头导航条）或者把某个路由整体切主题。

### 4.3 组件级覆盖

全局覆盖走主题的 `components` 字段，局部微调走 `sx`：

```tsx
// 全局：所有 Button 圆角改 20px
const theme = createTheme({
  components: {
    MuiButton: {
      styleOverrides: {
        root: { borderRadius: 20 },
      },
    },
  },
});

// 局部：只改这一个按钮
<Button sx={{ borderRadius: '20px', px: 4 }}>Custom Button</Button>
```

原则：一个设计决策影响全站就用 `components`，只影响眼前这一处就用 `sx`。

### 4.4 暗色模式

用状态驱动 `palette.mode`，主题对象用 `useMemo` 缓存，避免每次渲染都重建：

```tsx
import * as React from 'react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import CssBaseline from '@mui/material/CssBaseline';
import Switch from '@mui/material/Switch';
import Button from '@mui/material/Button';

function App() {
  const [mode, setMode] = React.useState<'light' | 'dark'>('light');

  const theme = React.useMemo(
    () => createTheme({ palette: { mode } }),
    [mode],
  );

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline /> {/* 统一的基础样式重置，暗色模式下背景色随之切换 */}
      <Switch onChange={() => setMode(mode === 'light' ? 'dark' : 'light')} />
      <Button>Hello</Button>
    </ThemeProvider>
  );
}
```

在 `styled` 或 `sx` 里写"仅暗色模式生效"的样式时，v6 起推荐用 `theme.applyStyles()` 取代手写 `theme.palette.mode` 三元判断：

```tsx
const MyButton = styled(Button)(({ theme }) => ({
  borderColor: '#000',
  ...theme.applyStyles('dark', {
    borderColor: '#fff',
  }),
}));
```

`applyStyles` 的价值在于配合 CSS 变量主题时能正确输出选择器，比三元判断更可移植，官方为这次替换提供了 codemod（见 8.2 节）。

---

## 5. 组件实战

### 5.1 Button

```tsx
import * as React from 'react';
import Button from '@mui/material/Button';
import ButtonGroup from '@mui/material/ButtonGroup';
import IconButton from '@mui/material/IconButton';
import Fab from '@mui/material/Fab';
import DeleteIcon from '@mui/icons-material/Delete';
import AddIcon from '@mui/icons-material/Add';

// 三种变体
<Button variant="text">Text</Button>
<Button variant="contained">Contained</Button>
<Button variant="outlined">Outlined</Button>

// 颜色与尺寸
<Button color="secondary" size="large">Secondary Large</Button>

// 加载状态（v6 起内置 loading prop）
<Button loading loadingPosition="start">
  Submitting
</Button>

// 图标按钮
<IconButton aria-label="delete">
  <DeleteIcon />
</IconButton>

// 浮动操作按钮
<Fab color="primary" aria-label="add">
  <AddIcon />
</Fab>

// 按钮组
<ButtonGroup variant="contained">
  <Button>One</Button>
  <Button>Two</Button>
  <Button>Three</Button>
</ButtonGroup>
```

`loading` 会同时禁用按钮并显示加载指示，`loadingPosition` 支持 `start`、`end`、`center` 三种位置，不需要再自己包 Spinner。

### 5.2 TextField 与 Select

```tsx
import * as React from 'react';
import TextField from '@mui/material/TextField';
import InputAdornment from '@mui/material/InputAdornment';
import SearchIcon from '@mui/icons-material/Search';
import FormControl from '@mui/material/FormControl';
import InputLabel from '@mui/material/InputLabel';
import Select, { SelectChangeEvent } from '@mui/material/Select';
import MenuItem from '@mui/material/MenuItem';

// 基本输入
<TextField label="Name" variant="outlined" />

// 密码输入
<TextField type="password" label="Password" autoComplete="current-password" />

// 多行文本
<TextField label="Description" multiline rows={4} variant="filled" />

// 校验与辅助文本
<TextField label="Email" helperText="请输入有效的邮箱地址" error />

// 带前置图标的搜索框
<TextField
  slotProps={{
    input: {
      startAdornment: (
        <InputAdornment position="start">
          <SearchIcon />
        </InputAdornment>
      ),
    },
  }}
/>

// 下拉选择
function AgeSelect() {
  const [age, setAge] = React.useState('');

  const handleChange = (event: SelectChangeEvent) => {
    setAge(event.target.value);
  };

  return (
    <FormControl fullWidth>
      <InputLabel id="age-label">Age</InputLabel>
      <Select labelId="age-label" value={age} onChange={handleChange} label="Age">
        <MenuItem value={10}>Ten</MenuItem>
        <MenuItem value={20}>Twenty</MenuItem>
      </Select>
    </FormControl>
  );
}
```

v9 中传给内部输入组件的 props 统一走 `slotProps.input`（旧写法 `InputProps` 已移除）。

### 5.3 Card

```tsx
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import CardActions from '@mui/material/CardActions';
import CardMedia from '@mui/material/CardMedia';
import Typography from '@mui/material/Typography';
import Button from '@mui/material/Button';

<Card sx={{ maxWidth: 345 }}>
  <CardMedia
    component="img"
    height="140"
    image="/static/images/cards/contemplative-reptile.jpg"
    alt="Contemplative Reptile"
  />
  <CardContent>
    <Typography variant="h5" component="div">
      Lizard
    </Typography>
    <Typography variant="body2" color="text.secondary">
      Lizards are a widespread group of squamate reptiles
    </Typography>
  </CardContent>
  <CardActions>
    <Button size="small">Share</Button>
    <Button size="small">Learn More</Button>
  </CardActions>
</Card>
```

### 5.4 Dialog

```tsx
import * as React from 'react';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogTitle from '@mui/material/DialogTitle';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogActions from '@mui/material/DialogActions';

function DeleteConfirm() {
  const [open, setOpen] = React.useState(false);

  return (
    <>
      <Button onClick={() => setOpen(true)}>删除</Button>
      <Dialog open={open} onClose={() => setOpen(false)}>
        <DialogTitle>删除确认</DialogTitle>
        <DialogContent>
          <DialogContentText>
            确定要删除这个项目吗？此操作无法撤销。
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)}>取消</Button>
          <Button onClick={() => setOpen(false)} autoFocus>
            确定
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
```

### 5.5 Table

```tsx
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TableRow from '@mui/material/TableRow';
import Paper from '@mui/material/Paper';

interface DessertRow {
  name: string;
  calories: number;
  fat: number;
  carbs: number;
}

const rows: DessertRow[] = [
  { name: 'Frozen yoghurt', calories: 159, fat: 6, carbs: 24 },
  { name: 'Ice cream sandwich', calories: 237, fat: 9, carbs: 37 },
];

<TableContainer component={Paper}>
  <Table>
    <TableHead>
      <TableRow>
        <TableCell>Dessert (100g serving)</TableCell>
        <TableCell align="right">Calories</TableCell>
        <TableCell align="right">Fat (g)</TableCell>
        <TableCell align="right">Carbs (g)</TableCell>
      </TableRow>
    </TableHead>
    <TableBody>
      {rows.map((row) => (
        <TableRow key={row.name}>
          <TableCell component="th" scope="row">{row.name}</TableCell>
          <TableCell align="right">{row.calories}</TableCell>
          <TableCell align="right">{row.fat}</TableCell>
          <TableCell align="right">{row.carbs}</TableCell>
        </TableRow>
      ))}
    </TableBody>
  </Table>
</TableContainer>
```

这个基础表格只管展示。排序、分页、虚拟滚动、行编辑，用 [MUI X 的 Data Grid](https://github.com/mui/mui-x)。

### 5.6 Grid

Grid 值得单独讲，因为它是 v6 到 v9 之间唯一动过名字的布局组件，也是升级时最容易踩的坑。v9 的 Grid 用 `size` 控制各断点下的列宽，子项默认就是网格项，不再需要 `item` prop：

```tsx
import Grid from '@mui/material/Grid';

<Grid container spacing={2}>
  <Grid size={{ xs: 12, md: 6 }}>
    <Item>左半（md 及以上）</Item>
  </Grid>
  <Grid size={{ xs: 12, md: 6 }}>
    <Item>右半（md 及以上）</Item>
  </Grid>
</Grid>
```

旧 API 的 `<Grid item xs={12} md={6}>` 写法属于 GridLegacy，v7 改名弃用、v9 彻底移除。新实现用 CSS 变量和 `gap` 属性，没有负 margin 带来的溢出问题，嵌套也不再有深度限制。

---

## 6. 样式进阶

### 6.1 styled 包装第三方组件

```tsx
import { styled } from '@mui/material/styles';
import Button from '@mui/material/Button';

const SuccessButton = styled(Button)(({ theme }) => ({
  backgroundColor: theme.palette.success.main,
  color: '#fff',
  padding: '10px 20px',
  '&:hover': {
    backgroundColor: theme.palette.success.dark,
  },
}));

<SuccessButton>Success</SuccessButton>
```

### 6.2 sx 属性

`sx` 是贴在组件上的即时样式出口，值可以直接引用主题里的 token（`p: 2` 是 16px、`bgcolor: 'background.paper'` 查主题调色板），是最常用的微调手段：

```tsx
<Box
  sx={{
    display: 'flex',
    flexDirection: 'column',
    p: 2,
    bgcolor: 'background.paper',
    borderRadius: 1,
    boxShadow: 3,
    '&:hover': {
      bgcolor: 'grey.100',
    },
  }}
>
  Content
</Box>
```

### 6.3 响应式

`sx` 里用断点对象，一个属性写出全断点的值：

```tsx
<Box sx={{ width: { xs: '100%', md: '50%' } }}>
  xs 全宽，md 起半宽
</Box>
```

需要 JS 层面感知断点（比如条件渲染整块 UI）用 `useMediaQuery`：

```tsx
import * as React from 'react';
import useMediaQuery from '@mui/material/useMediaQuery';

function ResponsiveLabel() {
  const isDesktop = useMediaQuery('(min-width:600px)');
  return <span>{isDesktop ? 'Desktop' : 'Mobile'}</span>;
}
```

两者分工：断点对象管样式，`useMediaQuery` 管逻辑。

---

## 7. 性能与包体积

### 7.1 导入方式

官方推荐按路径导入单个组件：

```tsx
// 推荐：路径导入，tree-shaking 在各类打包器下都可靠
import Button from '@mui/material/Button';
import TextField from '@mui/material/TextField';

// 也可用命名导入，体积收益取决于打包器能力
import { Button, TextField } from '@mui/material';
```

### 7.2 重组件懒加载

Dialog、Drawer 这类不首屏展示的组件可以拆到单独模块，用 `React.lazy` 按需加载：

```tsx
import { lazy, Suspense } from 'react';
import CircularProgress from '@mui/material/CircularProgress';

const HeavyDialog = lazy(() => import('./HeavyDialog'));

function App() {
  return (
    <Suspense fallback={<CircularProgress />}>
      <HeavyDialog />
    </Suspense>
  );
}
```

### 7.3 换 Pigment CSS

上面两条是通用手段，v6 之后多了一个针对性选项：把样式引擎换成 Pigment CSS。样式在构建时提取为静态 CSS，运行时零开销，官方明确说这能显著减小打包体积，且解锁 React Server Component 兼容。迁移成本是样式写法有一定限制，具体边界见官方[迁移指南](https://mui.com/material-ui/migration/migrating-to-pigment-css/)。

---

## 8. 版本升级

### 8.1 版本线现状

| 版本线 | 最新版本 | 发布日期 |
|--------|----------|----------|
| v9 | 9.4.0 | 2026-08-27 |
| v7 | 7.3.11 | 2026-05-07 |
| v6 | 6.5.0 | 2025-07-08 |
| v5 | 5.18.0 | 2025-07-08 |

v9 是当前稳定线。注意两点。其一，**没有 v8**：官方跳过 v8，让 Material UI 的 major 与 MUI X 对齐到 v9，从 v7 升级的目标版本直接是 v9。其二，v5 到 v9 每一代都支持 React 17 及以上（v9 的 peer 依赖是 `react: ^17.0.0 || ^18.0.0 || ^19.0.0`），升级 Material UI 大版本通常不需要先升 React。

### 8.2 v5 → v6（2024-08-27 发布）

这一代的主线是给样式引擎铺后路：

- **Pigment CSS 可选接入**：构建时提取样式，兼容 RSC。v6 中默认仍是 Emotion
- **Grid2 稳定**：`Unstable_Grid2` 去掉前缀变成 `Grid2`，尺寸 props 从 `xs`/`sm`/`md` 改为统一的 `size`，间距改用 CSS `gap` 实现
- **`theme.applyStyles()`**：替代 `theme.palette.mode` 三元判断的官方写法
- **移除 IE 11**：legacy bundle 和相关代码整体删除，浏览器目标整体上调（Safari 15.4、Chrome 109 起）

自动化迁移：

```bash
# Grid 尺寸/偏移 props 迁移（xs/sm/md → size）
npx @mui/codemod@latest v6.0.0/grid-v2-props src

# palette.mode 判断迁移到 applyStyles
npx @mui/codemod@latest v6.0.0/styled src
npx @mui/codemod@latest v6.0.0/sx-prop src
npx @mui/codemod@latest v6.0.0/theme-v6 src/theme.ts

# ListItemButton 的 component 属性变化
npx @mui/codemod@latest v6.0.0/list-item-button-prop src
```

### 8.3 v6 → v7（2025-03-26 发布）

- **ESM 规范化**：`package.json` 的 `exports` 字段明确声明 ESM 与 CommonJS 入口，修掉 Vite、webpack 下的模块解析问题，Node.js 下也能直接以 ESM 方式加载
- **Grid 正名**：新 Grid 接管 `Grid` 名字，旧 Grid 改名 `GridLegacy` 并标记弃用
- **slot 模式标准化**：所有组件统一 `slot`/`slotProps` API
- **CSS layers 支持**：通过 `StyledEngineProvider` 的 `enableCssLayer`（Next.js App Router 用 `AppRouterCacheProvider`）让 MUI 样式进入 CSS layer，覆盖样式的优先级问题大幅缓解
- **TypeScript 最低 4.9**（原 4.7），移除一批弃用 API

```bash
# Grid 旧 props 迁移
npx @mui/codemod@latest v7.0.0/grid-props src

# v7 从 @mui/lab 移除的组件改名处理
npx @mui/codemod@latest v7.0.0/lab-removed-components src
```

### 8.4 v7 → v9（2026-04-07 发布）

- **无障碍大版本**：键盘导航、焦点管理、DOM 结构向 Web 平台标准和对现代读屏软件的预期靠拢
- **GridLegacy 移除**：还停在旧 Grid API 的代码必须先迁到新 `size` 写法（参考官方 [Grid v2 迁移指南](https://mui.com/material-ui/migration/upgrade-to-grid-v2/)）
- **浏览器目标再上调**：Chrome 117、Firefox 121、Safari 17 起
- **行为变化**：ButtonBase 系组件上按 Enter/空格触发的 click 事件会向上冒泡，`onClick` 拿到的是 `MouseEvent`；Backdrop 不再默认给根节点加 `aria-hidden`；`component` 换渲染元素时需要配合 `nativeButton` prop 声明语义

```bash
# v9 只提供 system-props 一个 codemod，整体迁移量不大
npx @mui/codemod@latest v9.0.0/system-props src
```

### 8.5 升级路径建议

跨多个大版本时逐级升：先 v5 → v6，跑 v6 codemod；再 v6 → v7；最后 v7 → v9。每升一级跑通构建和测试再进下一级，出问题时回退范围清晰。`@mui/icons-material`、`@mui/system`、`@mui/lab` 这些同仓库的包跟着主包一起升；`@mui/x-*` 系列（MUI X）独立版本线，不动。

完整的逐项变更清单以官方迁移指南为准：[v6](https://mui.com/material-ui/migration/upgrade-to-v6/)、[v7](https://mui.com/material-ui/migration/upgrade-to-v7/)、[v9](https://mui.com/material-ui/migration/upgrade-to-v9/)。

---

## 9. 与同类组件库对比

三者的差异首先是设计语言和服务场景，其次才是组件数量这类表面指标。

**Ant Design** 的重心是中后台企业应用，表格、表单、布局等企业场景组件开箱程度高，中文文档和国内社区积累深，国际化文案内置。如果你的产品是运营后台、管理系统这一类，Ant Design 的默认形态离需求更近。

**Chakra UI** 把样式组合的灵活性放在第一位，API 更贴近原生 CSS 心智，组件集比 Material UI 小。适合设计语言自主、组件需求不重的产品。它同样基于 Emotion。

**Material UI** 的优势在于 Material Design 规范的完整实现和十余年的组件行为打磨：键盘交互、焦点管理、RTL、无障碍这些隐性成本已经被付过。代价是要接受 Material Design 的默认观感——不接受就做深度主题定制，或者干脆用 Base UI 自己搭。

一个实用的选择顺序：有明确设计规范且与 Material Design 冲突的，选 Base UI 或 Chakra UI 起步；Material Design 可接受、要稳要全的，选 Material UI；中文中后台、要开箱即用企业组件的，选 Ant Design。

---

## FAQ

**必须安装 Emotion 吗？v9 有没有脱离运行时样式的选项？**

默认路径必须装，`@emotion/react` 和 `@emotion/styled` 是 v9 的 peer 依赖。想脱离运行时，走 Pigment CSS 路线（v6 起可选），代价是迁移工作量和样式写法限制。

**为什么没有 Material UI v8？**

官方刻意跳过：让 Material UI 与 MUI X 从 v9 起使用相同的 major 版本号，方便跨库协调改进（比如无障碍升级）和版本兼容管理。从 v7 升级，目标版本就是 v9。

**升级 Material UI 时，MUI X 要一起升吗？**

不需要。MUI X 独立版本线，官方迁移指南明确说明升级 Material UI 时 `@mui/x-*` 包保持不动。

**旧项目卡在 v4 怎么办？**

先升到 v5。v4 停在 `@material-ui/core` 4.12.4（2022 年 4 月发布）不再更新，v5 起包名改为 `@mui/material`，样式引擎从 JSS 换成 Emotion，是跨度最大的一轮。到 v5 之后，再按 8.2 到 8.4 节逐级走。

---

## 自测题

1. 装完 `@mui/material` 后页面报缺依赖，大概率缺了什么？
2. v7 里 `<Grid item xs={12} md={6}>` 这行代码升级到 v9 后应该写成什么？
3. 为什么升级 Material UI 到 v9 时不需要动 `@mui/x-data-grid`？
4. 想让全站按钮圆角变成 20px，应该用 `components.MuiButton.styleOverrides` 还是逐个按钮加 `sx`？为什么？
5. 项目要上 React Server Component，样式层有哪条路可走？

**参考答案**

1. 缺 Emotion。`@emotion/react`（≥11.5.0）和 `@emotion/styled` 是 peer 依赖，需要显式安装。
2. `<Grid size={{ xs: 12, md: 6 }}>`。旧 Grid 在 v7 改名 GridLegacy，v9 移除；新 Grid 用 `size` 对象表达断点尺寸，且不再需要 `item`。
3. MUI X 是独立版本线，不跟随 Material UI 的 major 版本。
4. 用 `styleOverrides`。全站性的设计决策改一处主题即可；`sx` 适合局部一次性微调，逐个按钮加会遗漏且难维护。
5. 迁移到 Pigment CSS。它在构建时提取样式、无运行时开销，是官方为 RSC 兼容提供的方案；Emotion 是运行时 CSS-in-JS，与 RSC 不兼容。

---

## 进阶路径

按主题深入，全部指向官方文档：

- **主题系统**：[Theming](https://mui.com/material-ui/customization/theming/) 讲主题结构、`components` 覆盖与作用域；[暗色模式](https://mui.com/material-ui/customization/dark-mode/) 讲明暗切换与 SSR 注意事项
- **布局**：[Grid](https://mui.com/material-ui/react-grid/) 覆盖 `size`、offset、嵌套等新 API 的完整用法
- **样式**：[容器查询](https://mui.com/material-ui/customization/container-queries/)（v6 起）按容器而非视口做响应式
- **样式引擎**：[Pigment CSS 迁移指南](https://mui.com/material-ui/migration/migrating-to-pigment-css/)
- **升级**：[v6](https://mui.com/material-ui/migration/upgrade-to-v6/) / [v7](https://mui.com/material-ui/migration/upgrade-to-v7/) / [v9](https://mui.com/material-ui/migration/upgrade-to-v9/) 官方迁移指南，以及 [Grid v2 迁移](https://mui.com/material-ui/migration/upgrade-to-grid-v2/)
- **源码与发布**：[GitHub 仓库](https://github.com/mui/material-ui)、[官方博客](https://mui.com/blog/)（大版本发布公告都在这里）

---

**附录：相关资源**

- GitHub：https://github.com/mui/material-ui
- 官方文档：https://mui.com/material-ui/
- 官方博客：https://mui.com/blog/
- MUI X（高级组件）：https://github.com/mui/mui-x
- Base UI：https://base-ui.com/
- 社区示例：https://github.com/mui/material-ui/tree/master/examples
