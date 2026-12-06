import type {
  DeskType,
  DeformType,
  InkPreset,
  LightType,
  LookMode,
  PaperTemplate,
  PenType,
  PresetHandInfo,
  RenderOptions,
  SheetKind,
  StockType,
  StudioDocument,
} from '../types/holograph';

export const PRESET_HANDS: PresetHandInfo[] = [
  { id: 'neatest', handKey: 'preset:neatest', zh: '最工整', en: 'Neatest', tagZh: '楷正清晰', tagEn: 'Crisp & tidy', slantDeg: 0, weight: 460, letterSpacing: 0.03, installed: true },
  { id: 'neat', handKey: 'preset:neat', zh: '工整', en: 'Neat', tagZh: '均衡自然', tagEn: 'Balanced', slantDeg: -1.5, weight: 450, letterSpacing: 0.02, installed: true },
  { id: 'neat_slim', handKey: 'preset:neat_slim', zh: '工整清秀', en: 'Neat Slim', tagZh: '清瘦秀气', tagEn: 'Delicate', slantDeg: -1, weight: 400, letterSpacing: 0.01, installed: true },
  { id: 'neat_round', handKey: 'preset:neat_round', zh: '工整圆润', en: 'Neat Round', tagZh: '柔和饱满', tagEn: 'Soft curves', slantDeg: 0, weight: 480, letterSpacing: 0.03, installed: true },
  { id: 'neat_slant', handKey: 'preset:neat_slant', zh: '工整右斜', en: 'Neat Slant', tagZh: '微倾流畅', tagEn: 'Slight tilt', slantDeg: -5, weight: 450, letterSpacing: 0.02, installed: true },
  { id: 'neat_square', handKey: 'preset:neat_square', zh: '工整楷正', en: 'Neat Square', tagZh: '端庄方正', tagEn: 'Structured', slantDeg: 0, weight: 500, letterSpacing: 0.02, installed: true },
  { id: 'round', handKey: 'preset:round', zh: '圆润', en: 'Round', tagZh: '可爱圆角', tagEn: 'Rounded', slantDeg: -1, weight: 500, letterSpacing: 0.04, installed: true },
  { id: 'tall', handKey: 'preset:tall', zh: '瘦长', en: 'Tall', tagZh: '纵向修长', tagEn: 'Elongated', slantDeg: -2, weight: 420, letterSpacing: 0.0, installed: true },
  { id: 'wide', handKey: 'preset:wide', zh: '扁宽', en: 'Wide', tagZh: '舒展宽体', tagEn: 'Broad', slantDeg: 0, weight: 480, letterSpacing: 0.06, installed: true },
  { id: 'upright', handKey: 'preset:upright', zh: '方正', en: 'Upright', tagZh: '直立硬朗', tagEn: 'Vertical', slantDeg: 0.5, weight: 520, letterSpacing: 0.02, installed: true },
  { id: 'slanted', handKey: 'preset:slanted', zh: '右斜', en: 'Slanted', tagZh: '明显倾斜', tagEn: 'Italic tilt', slantDeg: -8.5, weight: 440, letterSpacing: 0.02, installed: true },
  { id: 'cursive', handKey: 'preset:cursive', zh: '连笔', en: 'Cursive', tagZh: '行云流水', tagEn: 'Connected', slantDeg: -7, weight: 430, letterSpacing: -0.01, installed: true },
  { id: 'hurried', handKey: 'preset:hurried', zh: '潦草', en: 'Hurried', tagZh: '赶时间感', tagEn: 'Fast rush', slantDeg: -10, weight: 420, letterSpacing: 0.01, installed: true },
  { id: 'big', handKey: 'preset:big', zh: '字大', en: 'Big', tagZh: '大气舒放', tagEn: 'Large script', slantDeg: -2, weight: 500, letterSpacing: 0.05, installed: true },
  { id: 'small', handKey: 'preset:small', zh: '字小', en: 'Small', tagZh: '紧凑细致', tagEn: 'Compact', slantDeg: -1, weight: 420, letterSpacing: 0.0, installed: true },
];

export const PAPER_TEMPLATES: PaperTemplate[] = [
  // Ruled
  { id: 'ruled_cream', zh: '米黄横线（双栏 iPad）', en: 'Cream Ruled (2-Col)', category: 'ruled', bgHex: '#FDFCE8', ruleHex: '#D0D2D3', pattern: 'two_column' },
  { id: 'ruled_blue', zh: '白底蓝横线（红边线）', en: 'Blue Ruled + Margin', category: 'ruled', bgHex: '#FAFAF6', ruleHex: '#96B6DE', marginHex: '#E27878', pattern: 'ruled' },
  { id: 'ruled_wide', zh: '宽横线 8.7 mm', en: 'Wide Ruled 8.7mm', category: 'ruled', bgHex: '#FCFCF9', ruleHex: '#D0D2D3', pattern: 'ruled' },
  { id: 'ruled_medium', zh: '中横线 7.1 mm', en: 'College Ruled 7.1mm', category: 'ruled', bgHex: '#FCFCF9', ruleHex: '#D0D2D3', pattern: 'ruled' },
  { id: 'ruled_narrow', zh: '窄横线 6.0 mm', en: 'Narrow Ruled 6mm', category: 'ruled', bgHex: '#FCFCF9', ruleHex: '#D0D2D3', pattern: 'ruled' },
  { id: 'ruled_margin', zh: '活页蓝线红边线', en: 'Spiral Ruled Margin', category: 'ruled', bgHex: '#FCFCF9', ruleHex: '#B2CAE6', marginHex: '#E27878', pattern: 'ruled' },
  { id: 'ruled_gray_ipad', zh: '灰横线（iPad 模板）', en: 'Gray Ruled (iPad)', category: 'ruled', bgHex: '#FAFAFA', ruleHex: '#D6D6D8', pattern: 'ruled' },
  { id: 'ruled_kraft', zh: '牛皮纸横线', en: 'Kraft Ruled', category: 'ruled', bgHex: '#DECCAC', ruleHex: '#B09670', pattern: 'ruled' },
  { id: 'ruled_pastel_blue', zh: '浅蓝底横线', en: 'Pastel Blue Ruled', category: 'ruled', bgHex: '#E8F0FA', ruleHex: '#AAC0DE', pattern: 'ruled' },
  { id: 'ruled_pastel_green', zh: '浅绿底横线', en: 'Pastel Green Ruled', category: 'ruled', bgHex: '#E8F6EA', ruleHex: '#A0C8AA', pattern: 'ruled' },
  { id: 'two_column', zh: '两栏横线', en: 'Two-Column Ruled', category: 'ruled', bgHex: '#FCFCFA', ruleHex: '#D0D2D3', pattern: 'two_column' },
  // Grid & Dots
  { id: 'grid', zh: '5 mm 绿方格', en: '5mm Mint Grid', category: 'grid', bgHex: '#FBFBF8', ruleHex: '#B0CEC4', pattern: 'grid' },
  { id: 'grid4', zh: '4 mm 细方格', en: '4mm Fine Grid', category: 'grid', bgHex: '#FBFBF8', ruleHex: '#B0CEC4', pattern: 'grid' },
  { id: 'grid5_blue', zh: '5 mm 蓝方格', en: '5mm Blue Grid', category: 'grid', bgHex: '#FBFBF9', ruleHex: '#B4C6E2', pattern: 'grid' },
  { id: 'dots5', zh: '5 mm 点阵', en: '5mm Dot Grid', category: 'grid', bgHex: '#FBFBF9', ruleHex: '#96969A', pattern: 'dots' },
  { id: 'graph_mm', zh: '毫米坐标纸', en: 'Millimeter Graph', category: 'grid', bgHex: '#FCFCF7', ruleHex: '#ECA878', pattern: 'graph' },
  { id: 'engineering', zh: '工程计算纸（绿底）', en: 'Engineering Pad', category: 'grid', bgHex: '#E2F0D6', ruleHex: '#96C496', pattern: 'engineering' },
  // School & Notes
  { id: 'answer_sheet', zh: '答题纸（姓名学号栏）', en: 'Answer Sheet', category: 'school', bgHex: '#FDFDFB', ruleHex: '#CECECE', pattern: 'answer_sheet' },
  { id: 'lab_report', zh: '实验报告纸', en: 'Lab Report', category: 'school', bgHex: '#FDFDFB', ruleHex: '#D0D0D2', pattern: 'lab_report' },
  { id: 'exercise_book', zh: '作业本（第 次作业）', en: 'Exercise Book', category: 'school', bgHex: '#F6F4EC', ruleHex: '#96B6DE', marginHex: '#E27878', pattern: 'ruled' },
  { id: 'cornell', zh: '康奈尔笔记', en: 'Cornell Notes', category: 'school', bgHex: '#FCFCFA', ruleHex: '#C8CCD2', marginHex: '#788296', pattern: 'cornell' },
  { id: 'legal_yellow', zh: '黄色法律便笺', en: 'Yellow Legal Pad', category: 'school', bgHex: '#FCF4AA', ruleHex: '#96B0CE', marginHex: '#DC6E6E', pattern: 'ruled' },
  // Blank & Dark
  { id: 'blank_white', zh: '空白白纸', en: 'Blank White', category: 'blank_dark', bgHex: '#FCFCFA', ruleHex: 'transparent', pattern: 'blank' },
  { id: 'blank', zh: '无痕空白（自适行距）', en: 'Blank Natural', category: 'blank_dark', bgHex: '#FCFBF7', ruleHex: 'transparent', pattern: 'blank' },
  { id: 'scratch', zh: '草稿纸（暖色无线）', en: 'Scratch Paper', category: 'blank_dark', bgHex: '#ECE6D4', ruleHex: 'transparent', pattern: 'blank' },
  { id: 'dark_ruled', zh: '深色横线（仅屏幕/PDF）', en: 'Dark Ruled (Screen)', category: 'blank_dark', bgHex: '#262A32', ruleHex: '#4A505E', pattern: 'ruled', screenOnly: true, defaultInkHex: '#ECECE4' },
  { id: 'dark_dots', zh: '深色点阵（仅屏幕/PDF）', en: 'Dark Dots (Screen)', category: 'blank_dark', bgHex: '#18181B', ruleHex: '#54545A', pattern: 'dots', screenOnly: true, defaultInkHex: '#F0F0EC' },
];

export const PEN_TYPES: { id: PenType; zh: string; en: string; descZh: string; descEn: string }[] = [
  { id: 'gel', zh: '中性笔', en: 'Gel Pen', descZh: '顺滑饱和', descEn: 'Smooth & crisp' },
  { id: 'ballpoint', zh: '圆珠笔', en: 'Ballpoint', descZh: '微带油墨颗粒', descEn: 'Subtle oil grain' },
  { id: 'fountain', zh: '钢笔', en: 'Fountain', descZh: '笔锋粗细变化', descEn: 'Expressive nib' },
  { id: 'pencil', zh: '铅笔', en: 'Pencil', descZh: '石墨浅灰质感', descEn: 'Graphite texture' },
];

export const INK_PRESETS: { id: InkPreset; zh: string; en: string; hex: string }[] = [
  { id: 'black', zh: '碳素黑', en: 'Black', hex: '#1E2128' },
  { id: 'gel', zh: '中性深蓝黑', en: 'Gel Charcoal', hex: '#262A3C' },
  { id: 'darkblue', zh: '蓝黑墨水', en: 'Dark Blue', hex: '#1B3166' },
  { id: 'blue', zh: '宝蓝', en: 'Blue', hex: '#1D4ED8' },
  { id: 'red', zh: '批改红', en: 'Red', hex: '#B91C1C' },
  { id: 'green', zh: '墨绿', en: 'Green', hex: '#166534' },
  { id: 'graphite', zh: '铅笔灰', en: 'Graphite', hex: '#52525B' },
];

export const LOOK_MODES: { id: LookMode; zh: string; en: string }[] = [
  { id: 'pdf', zh: 'PDF 矢量', en: 'PDF Vector' },
  { id: 'ipad', zh: 'iPad 高清', en: 'iPad PNG' },
  { id: 'photo', zh: '手机拍照', en: 'Photo' },
  { id: 'scan', zh: '平板扫描', en: 'Scan' },
  { id: 'scanapp', zh: '扫描 App', en: 'Scan App' },
];

export const DESK_OPTIONS: { id: DeskType; zh: string; en: string; swatch: string }[] = [
  { id: 'wood', zh: '原木桌面', en: 'Wood Desk', swatch: 'linear-gradient(135deg, #B6895B 0%, #8E6239 100%)' },
  { id: 'white_desk', zh: '白色书桌', en: 'White Desk', swatch: 'linear-gradient(135deg, #ECEEF2 0%, #D8DCE4 100%)' },
  { id: 'cloth', zh: '浅灰桌布', en: 'Cloth Mat', swatch: 'linear-gradient(135deg, #9DA6B3 0%, #7C8594 100%)' },
  { id: 'book', zh: '垫书本上', en: 'On Textbook', swatch: 'linear-gradient(135deg, #526680 0%, #384961 100%)' },
  { id: 'stack', zh: '一叠纸张', en: 'Paper Stack', swatch: 'linear-gradient(135deg, #EAE6DA 0%, #CFC8B8 100%)' },
];

export const STOCK_OPTIONS: { id: StockType; zh: string; en: string }[] = [
  { id: 'print', zh: '普通打印纸', en: 'Print Paper' },
  { id: 'notebook', zh: '笔记本纸', en: 'Notebook' },
  { id: 'spiral', zh: '线圈活页纸', en: 'Spiral Pad' },
  { id: 'exercise', zh: '作业本纸', en: 'Exercise Book' },
  { id: 'scratch', zh: '轻质草稿纸', en: 'Scratch Sheet' },
  { id: 'legal', zh: '法律便笺纸', en: 'Legal Pad' },
];

export const DEFORM_OPTIONS: { id: DeformType; zh: string; en: string }[] = [
  { id: 'flat', zh: '平整', en: 'Flat' },
  { id: 'curl', zh: '轻微卷边', en: 'Edge Curl' },
  { id: 'crease', zh: '对折折痕', en: 'Fold Crease' },
  { id: 'wrinkle', zh: '自然褶皱', en: 'Wrinkle' },
  { id: 'corner', zh: '折角', en: 'Folded Corner' },
];

export const LIGHT_OPTIONS: { id: LightType; zh: string; en: string }[] = [
  { id: 'daylight', zh: '自然日光', en: 'Daylight' },
  { id: 'lamp', zh: '暖色台灯', en: 'Desk Lamp' },
  { id: 'shadow', zh: '侧光投影', en: 'Soft Shadow' },
  { id: 'flash', zh: '手机闪光灯', en: 'Phone Flash' },
];

export const SHEET_OPTIONS: { id: SheetKind; zh: string; en: string; detailZh: string; detailEn: string; mins: number }[] = [
  {
    id: 'short_zh',
    zh: '中文短表',
    en: 'Chinese Short',
    detailZh: '15 个汉字 + 数字两遍 + 15 小写字母 + 14 符号 + 两行自由书写',
    detailEn: '15 Chinese chars, digits ×2, 15 letters, 14 symbols, 2 free lines',
    mins: 5,
  },
  {
    id: 'long_zh',
    zh: '中文长表',
    en: 'Chinese Full',
    detailZh: '30 个汉字 + 全部字母 + 25 希腊字母 + 45 符号 + 3 公式 + 自由书写',
    detailEn: '30 Chinese chars, all letters, 25 Greek, 45 symbols, 3 formulas',
    mins: 15,
  },
  {
    id: 'short_en',
    zh: '英文短表',
    en: 'English Short',
    detailZh: '数字 + 小写字母 + 常用数学符号 + 两行英文书写',
    detailEn: 'Digits, lowercase letters, math symbols, 2 lines of English prose',
    mins: 5,
  },
  {
    id: 'long_en',
    zh: '英文长表',
    en: 'English Full',
    detailZh: '完整英文字母 + 25 希腊字母 + 45 数学符号 + 公式与校验行',
    detailEn: 'Full alphabet, 25 Greek letters, 45 math symbols, formulas & check lines',
    mins: 15,
  },
  {
    id: 'supp_zh',
    zh: '中文补充表（补齐字母/符号）',
    en: 'Chinese Supplement Sheet',
    detailZh: '配合手写作业 PDF 使用：补全数字、大小写字母、15 常用希腊字母与 31 数学符号',
    detailEn: 'Pairs with homework PDFs: digits, letters, 15 Greek & 31 math symbols',
    mins: 8,
  },
  {
    id: 'supp_en',
    zh: '英文补充表（补齐符号/希腊字母）',
    en: 'English Supplement Sheet',
    detailZh: '配合作业 PDF 使用：补全缺失字母、希腊字母与 31 常用数学符号',
    detailEn: 'Pairs with homework PDFs: missing letters, Greek & 31 math symbols',
    mins: 8,
  },
];

export interface EditorSnippet {
  id: string;
  labelZh: string;
  labelEn: string;
  code: string;
}

export const EDITOR_SNIPPETS: EditorSnippet[] = [
  { id: 'inline', labelZh: '行内公式', labelEn: 'Inline $', code: '$E = mc^2$' },
  { id: 'display', labelZh: '块级公式', labelEn: 'Display $$', code: '\n$$\n\\int_{0}^{\\infty} e^{-x^2}\\,dx = \\frac{\\sqrt{\\pi}}{2}\n$$\n' },
  { id: 'align', labelZh: '多行推导', labelEn: 'align*', code: '\n\\begin{align*}\nL &= T - V \\\\\n  &= \\frac{1}{2}m\\dot{x}^2 - \\frac{1}{2}kx^2\n\\end{align*}\n' },
  { id: 'matrix', labelZh: '矩阵', labelEn: 'Matrix', code: '\\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}' },
  { id: 'cases', labelZh: '分段函数', labelEn: 'Cases', code: 'f(x) = \\begin{cases} x^2, & x \\ge 0, \\\\ 0, & x < 0. \\end{cases}' },
  {
    id: 'tikz',
    labelZh: 'TikZ 受力图',
    labelEn: 'TikZ Diagram',
    code: '\n```tikz\n\\begin{tikzpicture}[scale=1.2, >=Stealth]\n  \\draw (0,0) -- (4,0) -- (4,2.3) -- cycle;\n  \\draw[->, very thick] (2,1.15) -- (2,0.15) node[below] {$mg$};\n\\end{tikzpicture}\n```\n',
  },
  { id: 'chem', labelZh: '化学式', labelEn: '\\ce{}', code: '$\\ce{2H2 + O2 -> 2H2O}$' },
];

export interface CourseTemplate {
  id: string;
  titleZh: string;
  titleEn: string;
  courseZh: string;
  courseEn: string;
  format: 'md' | 'tex';
  recommendedPaper: string;
  recommendedHand: string;
  content: string;
}

export const COURSE_TEMPLATES: CourseTemplate[] = [
  {
    id: 'mechanics_zh',
    titleZh: '理论力学 · 拉格朗日方程',
    titleEn: 'Theoretical Mechanics',
    courseZh: '物理与力学',
    courseEn: 'Physics',
    format: 'md',
    recommendedPaper: 'ruled_cream',
    recommendedHand: 'preset:neat',
    content: `# 理论力学 作业 7

1. 单摆的拉格朗日量 $L = \\frac{1}{2}ml^2\\dot{\\theta}^2 + mgl\\cos\\theta$，写出运动方程。

解：由拉格朗日方程 $\\dfrac{d}{dt}\\dfrac{\\partial L}{\\partial \\dot{\\theta}} - \\dfrac{\\partial L}{\\partial \\theta} = 0$，

$$
ml^2\\ddot{\\theta} + mgl\\sin\\theta = 0 \\quad \\Rightarrow \\quad \\ddot{\\theta} + \\frac{g}{l}\\sin\\theta = 0 .
$$

小角度时 $\\sin\\theta \\approx \\theta$，周期 $T = 2\\pi\\sqrt{l/g}$。

2. 刚体绕定轴转动，转动惯量 $I = \\int r^2\\, dm$。均匀细杆绕端点：$I = \\frac{1}{3}ml^2$。

3. 哈密顿正则方程：

$$
\\dot{q}_i = \\frac{\\partial H}{\\partial p_i}, \\qquad \\dot{p}_i = -\\frac{\\partial H}{\\partial q_i}, \\qquad i = 1, 2, \\dots, s .
$$`,
  },
  {
    id: 'prob_zh',
    titleZh: '概率论与数理统计 · 作业 4',
    titleEn: 'Probability & Statistics',
    courseZh: '数学基础',
    courseEn: 'Mathematics',
    format: 'md',
    recommendedPaper: 'answer_sheet',
    recommendedHand: 'preset:neat_slim',
    content: `# 概率论与数理统计 作业 4

1. 设 $X \\sim N(\\mu, \\sigma^2)$，求 $P(|X - \\mu| < 2\\sigma)$。

解：令 $Z = \\dfrac{X - \\mu}{\\sigma} \\sim N(0, 1)$，则

$$
P(|X - \\mu| < 2\\sigma) = P(|Z| < 2) = 2\\Phi(2) - 1 \\approx 0.9545
$$

2. 设随机变量 $X$ 的概率密度为

$$
f(x) = \\begin{cases} 2x, & 0 < x < 1, \\\\ 0, & \\text{其他}. \\end{cases}
$$

求 $E(X)$ 和 $D(X)$。

解：

\\begin{align*}
E(X) &= \\int_{0}^{1} x \\cdot 2x \\, dx = \\frac{2}{3}, \\\\
E(X^2) &= \\int_{0}^{1} x^2 \\cdot 2x \\, dx = \\frac{1}{2}, \\\\
D(X) &= E(X^2) - [E(X)]^2 = \\frac{1}{2} - \\frac{4}{9} = \\frac{1}{18}.
\\end{align*}

| $x$ | 0 | 1 | 2 |
|---|---|---|---|
| $P(X = x)$ | 0.25 | 0.5 | 0.25 |`,
  },
  {
    id: 'linalg_zh',
    titleZh: '线性代数 · 特征值与证明',
    titleEn: 'Linear Algebra',
    courseZh: '数学基础',
    courseEn: 'Mathematics',
    format: 'md',
    recommendedPaper: 'grid5_blue',
    recommendedHand: 'preset:neat_square',
    content: `# 线性代数 第五次作业

1. 求矩阵 $A = \\begin{pmatrix} 2 & 1 \\\\ 1 & 2 \\end{pmatrix}$ 的特征值和特征向量。

解：特征多项式为

$$
\\det(A - \\lambda E) = \\begin{vmatrix} 2-\\lambda & 1 \\\\ 1 & 2-\\lambda \\end{vmatrix} = (\\lambda - 1)(\\lambda - 3)
$$

所以 $\\lambda_1 = 1$，$\\lambda_2 = 3$。对 $\\lambda_1 = 1$，解 $(A - E)x = 0$ 得 $\\xi_1 = (1, -1)^T$；对 $\\lambda_2 = 3$ 得 $\\xi_2 = (1, 1)^T$。

2. 证明：若 $A^2 = A$，则 $A$ 的特征值只能是 $0$ 或 $1$。

证明：设 $A\\xi = \\lambda \\xi$，$\\xi \\neq 0$，则

\\begin{align*}
\\lambda \\xi &= A\\xi = A^2 \\xi \\\\
&= A(\\lambda \\xi) = \\lambda^2 \\xi ,
\\end{align*}

于是 $(\\lambda^2 - \\lambda)\\xi = 0$，又 $\\xi \\neq 0$，得 $\\lambda \\in \\{0, 1\\}$。 $\\square$`,
  },
  {
    id: 'tikz_force_zh',
    titleZh: '斜面滑轮受力图 · TikZ 手绘',
    titleEn: 'Force Diagram (TikZ)',
    courseZh: '力学与绘图',
    courseEn: 'TikZ Figures',
    format: 'md',
    recommendedPaper: 'engineering',
    recommendedHand: 'preset:neat_slant',
    content: `# 大学物理 · 斜面滑轮系统受力分析

1. 倾角为 $\\theta$ 的斜面顶端装一个定滑轮，$m_1$ 在斜面上，用轻绳跨过滑轮与悬挂的 $m_2$ 相连，$m_1$ 沿斜面向上运动。画出两物体的受力图。

\`\`\`tikz
\\begin{tikzpicture}[scale=1.35, >=Stealth]
  \\draw (0,0) -- (5,0) -- (5,2.887) -- cycle;
  \\draw (0.9,0) arc (0:30:0.9);
  \\node at (1.2,0.27) {$\\theta$};
  \\draw (5,2.887) circle (0.35);
  \\begin{scope}[rotate=30]
    \\draw (2.3,0) rectangle (3.5,0.7);
    \\node at (2.58,0.36) {$m_1$};
    \\draw[->, very thick] (2.9,0.7) -- (2.9,1.9) node[above] {$N$};
    \\draw[->, very thick] (3.5,0.35) -- (4.6,0.35) node[above left] {$T$};
    \\draw[->, very thick] (2.3,0.12) -- (1.2,0.12) node[above left] {$f$};
  \\end{scope}
  \\draw[->, very thick] (2.336,1.753) -- (2.336,0.55) node[below] {$m_1 g$};
  \\draw (5.08,0.85) rectangle (5.62,1.5);
  \\node at (5.35,1.18) {$m_2$};
\\end{tikzpicture}
\`\`\`

2. 由牛顿第二定律列出沿斜面方向和竖直方向的动力学方程：

$$
\\begin{cases}
T - m_1 g \\sin\\theta - \\mu m_1 g \\cos\\theta = m_1 a, \\\\
m_2 g - T = m_2 a.
\\end{cases}
$$`,
  },
];

export const DEFAULT_RENDER_OPTIONS: RenderOptions = {
  hand: 'preset:neat',
  paper: 'ruled_cream',
  look: 'pdf',
  exportLooks: ['pdf', 'photo'],
  pen: 'gel',
  ink: 'gel',
  penWidth: 1.0,
  messy: 1.0,
  useSplitMessy: false,
  messyText: 1.0,
  messyMath: 1.0,
  strikeouts: 0.0,
  figureStyle: 'freehand',
  header: '李明 2024010812 理论力学',
  headerAlign: 'right',
  headerPos: { x: 0.84, y: 0.055 },
  pageNumbers: true,
  maxPages: null,
  seed: 42,
  desk: 'wood',
  stock: 'notebook',
  deform: 'curl',
  light: 'daylight',
  scanMode: 'color',
};

export const INITIAL_DOCUMENTS: StudioDocument[] = [
  {
    id: 'doc-mechanics',
    title: '理论力学_作业7',
    format: 'md',
    content: COURSE_TEMPLATES[0].content,
    updatedAt: new Date().toISOString(),
    saved: true,
  },
  {
    id: 'doc-prob',
    title: '概率论_作业4',
    format: 'md',
    content: COURSE_TEMPLATES[1].content,
    updatedAt: new Date(Date.now() - 3600_000).toISOString(),
    saved: true,
  },
  {
    id: 'doc-tikz',
    title: '大学物理_受力分析',
    format: 'md',
    content: COURSE_TEMPLATES[3].content,
    updatedAt: new Date(Date.now() - 86400_000).toISOString(),
    saved: true,
  },
];

export function resolveInkHex(ink: string, paperId: string): string {
  if (ink.startsWith('#') && (ink.length === 7 || ink.length === 4)) {
    return ink;
  }
  const paper = PAPER_TEMPLATES.find((p) => p.id === paperId);
  if (paper?.screenOnly && (ink === 'black' || ink === 'gel')) {
    return paper.defaultInkHex ?? '#ECECE4';
  }
  const preset = INK_PRESETS.find((i) => i.id === ink);
  return preset?.hex ?? '#262A3C';
}
