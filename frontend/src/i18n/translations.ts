import type { Language } from '../types/holograph';

export interface Translations {
  app: {
    name: string;
    subtitle: string;
    navStudio: string;
    navHandwriting: string;
    navSettings: string;
    renderAction: string;
    rendering: string;
    statusLive: string;
    statusStarting: string;
    statusError: string;
    statusOffline: string;
    toggleSidebar: string;
    toggleInspector: string;
    toggleTheme: string;
  };
  sidebar: {
    documents: string;
    newDoc: string;
    importFile: string;
    dropHint: string;
    templates: string;
    history: string;
    noHistory: string;
    saved: string;
    saving: string;
    deleteDoc: string;
    useTemplate: string;
  };
  editor: {
    snippets: string;
    chars: string;
    lines: string;
    diagnostics: string;
    noErrors: string;
    autoSaved: string;
  };
  preview: {
    zoomIn: string;
    zoomOut: string;
    fitWidth: string;
    fitPage: string;
    prevPage: string;
    nextPage: string;
    exportBtn: string;
    exportPdf: string;
    exportPng: string;
    exportJpg: string;
    exportAll: string;
    saveAsTitle: string;
    saveAsFilenameLabel: string;
    saveAsDirLabel: string;
    saveAsConfirm: string;
    saveAsCancel: string;
    revealLocation: string;
    dragHeaderPill: string;
    snapLeft: string;
    snapCenter: string;
    snapRight: string;
    snapTop: string;
    offlineBannerTitle: string;
    offlineBannerDesc: string;
    screenOnlyWarning: string;
    readyStatus: string;
    renderingStatus: string;
    cancelRender: string;
    exportedToast: string;
  };
  inspector: {
    handSection: string;
    presetsTab: string;
    personalTab: string;
    managePersonal: string;
    noPersonalHands: string;
    paperSection: string;
    catAll: string;
    catRuled: string;
    catGrid: string;
    catSchool: string;
    catBlankDark: string;
    screenOnlyTag: string;
    penSection: string;
    inkColor: string;
    customColor: string;
    penWidth: string;
    realismSection: string;
    messyLabel: string;
    messyTidy: string;
    messyNatural: string;
    messyHurried: string;
    splitMessy: string;
    messyText: string;
    messyMath: string;
    strikeouts: string;
    figureStyle: string;
    figureFreehand: string;
    figureRuler: string;
    headerLabel: string;
    headerPlaceholder: string;
    headerPositionLabel: string;
    headerAlignLeft: string;
    headerAlignCenter: string;
    headerAlignRight: string;
    headerAlignCustom: string;
    headerDragHint: string;
    headerResetDefault: string;
    pageNumbers: string;
    maxPages: string;
    maxPagesUnlimited: string;
    seedLabel: string;
    randomizeSeed: string;
    photoSection: string;
    photoHint: string;
    deskLabel: string;
    stockLabel: string;
    deformLabel: string;
    lightLabel: string;
    scanFilterLabel: string;
    scanColor: string;
    scanGray: string;
    scanBw: string;
  };
  handwriting: {
    title: string;
    subtitle: string;
    importBundle: string;
    gpuReadyTitle: string;
    gpuReadyDesc: string;
    gpuUnavailableTitle: string;
    gpuUnavailableDesc: string;
    profilesHeading: string;
    noProfiles: string;
    useInStudio: string;
    rename: string;
    pregenCjk: string;
    pregenBusy: string;
    exportBundle: string;
    deleteProfile: string;
    calibrated: string;
    uncalibrated: string;
    createHeading: string;
    flowPdfTitle: string;
    flowPdfDesc: string;
    flowPaperTitle: string;
    flowPaperDesc: string;
    flowDigitalTitle: string;
    flowDigitalDesc: string;
    profileNameLabel: string;
    profileNamePlaceholder: string;
    buildModeLabel: string;
    modeFastTitle: string;
    modeFastDesc: string;
    modeQualityTitle: string;
    modeQualityDesc: string;
    sheetSelectLabel: string;
    exportSheetPdf: string;
    exportSheetWeb: string;
    uploadPdfHint: string;
    uploadPhotoHint: string;
    uploadDigitalHint: string;
    selectedFiles: string;
    startBuild: string;
    building: string;
    cancelBuild: string;
    progressHeading: string;
    prereqTitle: string;
    prereqGpu: string;
    prereqTorch: string;
    prereqModels: string;
    prereqReady: string;
    prereqMissing: string;
    goInstallMlPack: string;
    testInStudioCta: string;
    privacyNote: string;
  };
  settings: {
    title: string;
    tabRuntime: string;
    tabStorage: string;
    tabAppearance: string;
    tabLicenses: string;
    runtimeHeading: string;
    runtimeSubtitle: string;
    recheckHealth: string;
    restartSidecar: string;
    installAllMissing: string;
    installingAll: string;
    startEngineNow: string;
    installRepairPython: string;
    installTinytexBtn: string;
    viewDiagnostics: string;
    hideDiagnostics: string;
    sidecarRequiredHint: string;
    mirrorLabel: string;
    mirrorCn: string;
    mirrorOfficial: string;
    mirrorCustom: string;
    cancelInstall: string;
    retryInstall: string;
    showInstallLogs: string;
    hideInstallLogs: string;
    statusStarting: string;
    statusError: string;
    clearCache: string;
    openInOs: string;
    cardSidecar: string;
    cardTex: string;
    cardPresetPack: string;
    cardMlPack: string;
    statusHealthy: string;
    statusMissing: string;
    statusOptional: string;
    downloadOnline: string;
    importOffline: string;
    mirrorPlaceholder: string;
    installMlPack: string;
    storageHeading: string;
    storageSubtitle: string;
    dataRootLabel: string;
    modelsDirLabel: string;
    cacheDirLabel: string;
    outputDirLabel: string;
    browseBtn: string;
    savePathsBtn: string;
    pathsSaved: string;
    diskSummary: string;
    appearanceHeading: string;
    themeLabel: string;
    themeLight: string;
    themeDark: string;
    themeSystem: string;
    languageLabel: string;
    editorPrefsLabel: string;
    fontSizeLabel: string;
    wordWrapLabel: string;
    autoRenderLabel: string;
    licensesHeading: string;
    licensesSubtitle: string;
    nonCommercialAlert: string;
    copyBibtex: string;
    copied: string;
  };
}

export const TRANSLATIONS: Record<Language, Translations> = {
  'zh-CN': {
    app: {
      name: 'Holograph Studio',
      subtitle: '神经手写排版工作室',
      navStudio: '工作室',
      navHandwriting: '我的字迹',
      navSettings: '设置与环境',
      renderAction: '生成手写稿',
      rendering: '渲染中…',
      statusLive: '引擎已连接',
      statusStarting: '正在启动本地引擎…',
      statusError: '引擎启动异常',
      statusOffline: '离线预览模式',
      toggleSidebar: '切换左侧文档栏',
      toggleInspector: '切换右侧属性面板',
      toggleTheme: '切换浅色/深色外观',
    },
    sidebar: {
      documents: '文档列表',
      newDoc: '新建文档',
      importFile: '导入文件',
      dropHint: '拖入 .md / .tex / .txt',
      templates: '内置课程模板',
      history: '近期渲染记录',
      noHistory: '暂无渲染记录',
      saved: '已自动保存',
      saving: '保存中…',
      deleteDoc: '删除文档',
      useTemplate: '从模板新建',
    },
    editor: {
      snippets: '快捷片段',
      chars: '字',
      lines: '行',
      diagnostics: '诊断信息',
      noErrors: '语法检查通过，未发现 LaTeX / Markdown 错误',
      autoSaved: '自动保存已开启',
    },
    preview: {
      zoomIn: '放大',
      zoomOut: '缩小',
      fitWidth: '适应宽度',
      fitPage: '适应整页',
      prevPage: '上一页',
      nextPage: '下一页',
      exportBtn: '导出',
      exportPdf: '导出矢量 PDF…',
      exportPng: '导出高清 PNG…',
      exportJpg: '导出纸张照片 JPG…',
      exportAll: '导出全部格式…',
      saveAsTitle: '导出并另存为',
      saveAsFilenameLabel: '文件名',
      saveAsDirLabel: '保存目录',
      saveAsConfirm: '保存导出',
      saveAsCancel: '取消',
      revealLocation: '打开所在位置',
      dragHeaderPill: '拖动表头',
      snapLeft: '左对齐',
      snapCenter: '水平居中',
      snapRight: '右对齐',
      snapTop: '页眉基线',
      offlineBannerTitle: '本地模拟预览模式',
      offlineBannerDesc: 'Python 渲染引擎未连接，当前实时展示纸张、墨色与版式效果；启动内置引擎后将输出真实神经网络笔迹。',
      screenOnlyWarning: '当前深色纸张仅支持 iPad / PDF 矢量输出，拍照与扫描模式将自动切换为浅色底纸。',
      readyStatus: '就绪',
      renderingStatus: '正在调用 XeLaTeX 与 SDT 笔迹引擎…',
      cancelRender: '取消渲染',
      exportedToast: '已准备导出文件',
    },
    inspector: {
      handSection: '手写字迹',
      presetsTab: '15 套预设',
      personalTab: '我的字迹',
      managePersonal: '管理与建档 →',
      noPersonalHands: '尚未建立个人字迹档案，可在“我的字迹”中导入或新建。',
      paperSection: '纸张模板',
      catAll: '全部',
      catRuled: '横线',
      catGrid: '方格点阵',
      catSchool: '作业笔记',
      catBlankDark: '空白/深色',
      screenOnlyTag: '仅屏幕/PDF',
      penSection: '笔型与墨水',
      inkColor: '墨水颜色',
      customColor: '自定义色值',
      penWidth: '笔迹粗细',
      realismSection: '工整度与版式',
      messyLabel: '整体潦草度',
      messyTidy: '工整 (0)',
      messyNatural: '自然 (1)',
      messyHurried: '赶时间 (3)',
      splitMessy: '分别调节文字与公式',
      messyText: '文字潦草度',
      messyMath: '公式潦草度',
      strikeouts: '写错划掉比例',
      figureStyle: 'TikZ 图形风格',
      figureFreehand: '徒手绘制',
      figureRuler: '直尺辅助',
      headerLabel: '首页表头（姓名 / 学号）',
      headerPlaceholder: '如：张三 2024010101 大学物理',
      headerPositionLabel: '表头位置',
      headerAlignLeft: '左对齐',
      headerAlignCenter: '居中',
      headerAlignRight: '右对齐',
      headerAlignCustom: '自由拖动',
      headerDragHint: '可直接在第 1 页预览图上拖动表头到任意位置',
      headerResetDefault: '重置默认',
      pageNumbers: '底部显示手写页码',
      maxPages: '最大页数限制',
      maxPagesUnlimited: '不限制',
      seedLabel: '随机种子',
      randomizeSeed: '换一种写法',
      photoSection: '实拍与扫描质感',
      photoHint: '在“手机拍照 / 扫描”视图下生效',
      deskLabel: '桌面背景',
      stockLabel: '纸张材质',
      deformLabel: '纸张变形',
      lightLabel: '环境光照',
      scanFilterLabel: '扫描 App 滤镜',
      scanColor: '彩色增强',
      scanGray: '灰度文档',
      scanBw: '黑白锐化',
    },
    handwriting: {
      title: '我的字迹 · 个人笔迹工坊',
      subtitle: '从你的 iPad 笔记、纸质收集单或数字手写样本构建专属字迹档案，并支持跨平台导出迁移。',
      importBundle: '导入 .holograph-hand 档案',
      gpuReadyTitle: 'NVIDIA CUDA GPU 就绪 · 支持本地建档与微调',
      gpuReadyDesc: '可在本机直接提取笔迹并运行快速建档或高清 SDT 微调；建好后可一键导出 .holograph-hand 迁移到 Mac 等无独显设备。',
      gpuUnavailableTitle: '无 CUDA 显卡 · 当前处于跨平台渲染模式',
      gpuUnavailableDesc: 'Mac 或纯 CPU 设备可直接渲染全部 15 套预设字迹与导入的个人档案。如需新建个人字迹，建议在 Windows NVIDIA 显卡电脑上构建后导出 .holograph-hand 导入本机。',
      profilesHeading: '已保存的个人字迹档案',
      noProfiles: '还没有个人字迹档案。从右侧开始创建，或点击右上角导入已有的 .holograph-hand 档案包。',
      useInStudio: '在工作室使用',
      rename: '重命名',
      pregenCjk: '预生成 3500 汉字 (Win→Mac)',
      pregenBusy: '预生成中…',
      exportBundle: '导出档案包',
      deleteProfile: '删除',
      calibrated: '已校准版式',
      uncalibrated: '未校准',
      createHeading: '新建个人字迹档案',
      flowPdfTitle: '1. 导入 iPad 手写笔记 PDF',
      flowPdfDesc: '直接读取 GoodNotes / Notability / Apple Notes 导出的手写作业 PDF，自动忽略荧光笔。建议包含 300+ 汉字。',
      flowPaperTitle: '2. 纸质收集单打印与拍照',
      flowPaperDesc: '生成并打印短表（~5 分钟）或长表（~15 分钟），手写完成后平放拍照或扫描上传，顺序不限。',
      flowDigitalTitle: '3. 平板数字收集单 / 网页手写',
      flowDigitalDesc: '导出空白 PDF 在平板书写，或打开网页版收集单直接手写并导入导出的 PDF / JSON 笔迹文件。',
      profileNameLabel: '字迹档案名称',
      profileNamePlaceholder: '例如：林知行_日常手写（不要含 / 或 preset_）',
      buildModeLabel: '建档质量模式',
      modeFastTitle: '快速建档 (Fast)',
      modeFastDesc: '不微调生成网络，约 3–5 分钟完成，适合快速体验',
      modeQualityTitle: '高清微调 (Quality)',
      modeQualityDesc: '在 GPU 上微调 SDT 汉字生成模型，约 15–30 分钟，还原度最高',
      sheetSelectLabel: '选择收集单规格',
      exportSheetPdf: '生成空白 PDF 收集单',
      exportSheetWeb: '导出网页版收集单 (HTML)',
      uploadPdfHint: '点击选择或拖入一个或多个手写作业 PDF 文件',
      uploadPhotoHint: '点击选择填好的收集单照片或扫描件 (JPG / PNG / HEIC)',
      uploadDigitalHint: '点击选择在平板上填好的 PDF 或网页导出的 .json 笔迹文件',
      selectedFiles: '已选文件',
      startBuild: '开始构建个人字迹',
      building: '正在构建字迹档案…',
      cancelBuild: '取消训练',
      progressHeading: '构建进度与实时日志',
      prereqTitle: '本地个人字迹训练环境检查',
      prereqGpu: 'NVIDIA CUDA 显卡',
      prereqTorch: 'PyTorch CUDA 运行库',
      prereqModels: 'SDT 与汉字识别模型',
      prereqReady: '已就绪',
      prereqMissing: '未安装',
      goInstallMlPack: '一键前往安装训练扩展包 →',
      testInStudioCta: '用此字迹前往工作室测试渲染 →',
      privacyNote: '隐私说明：你的作业、收集单与个人字迹档案仅保存在本地存储目录中，绝不上传云端。',
    },
    settings: {
      title: '设置与运行环境管理',
      tabRuntime: '运行环境与资源包',
      tabStorage: '存储与输出目录',
      tabAppearance: '外观与语言',
      tabLicenses: '开源许可与致谢',
      runtimeHeading: '零配置运行环境健康面板',
      runtimeSubtitle: '所有核心引擎与排版组件均独立内置，无需手动安装 Python、Git 或系统 TeX Live。',
      recheckHealth: '重新检测环境',
      restartSidecar: '重启引擎',
      installAllMissing: '一键安装全部缺失组件',
      installingAll: '正在依次安装…',
      startEngineNow: '立即启动',
      installRepairPython: '一键下载安装 / 修复引擎',
      installTinytexBtn: '一键下载并安装 TinyTeX',
      viewDiagnostics: '查看启动诊断日志',
      hideDiagnostics: '收起诊断日志',
      sidecarRequiredHint: '请先启动或一键安装上方 Python 本地引擎',
      mirrorLabel: '下载源',
      mirrorCn: '自动国内镜像加速',
      mirrorOfficial: '官方源 (GitHub / PyTorch)',
      mirrorCustom: '自定义镜像',
      cancelInstall: '取消安装',
      retryInstall: '重试安装',
      showInstallLogs: '展开实时安装日志',
      hideInstallLogs: '收起实时安装日志',
      statusStarting: '正在启动…',
      statusError: '启动异常',
      clearCache: '清理渲染缓存',
      openInOs: '打开目录',
      cardSidecar: 'Python 本地引擎 (Sidecar)',
      cardTex: '内置 XeLaTeX (TinyTeX) 与 Pandoc',
      cardPresetPack: '预设字迹与符号数据包 (~210 MB)',
      cardMlPack: '个人字迹训练扩展包 (PyTorch CUDA + SDT)',
      statusHealthy: '已就绪',
      statusMissing: '待安装',
      statusOptional: '按需可选',
      downloadOnline: '在线下载并校验',
      importOffline: '导入本地 .tar.gz 离线包',
      mirrorPlaceholder: '可选：镜像加速地址 (默认 GitHub Releases)',
      installMlPack: '安装 / 配置训练扩展包',
      storageHeading: '自定义数据、缓存与输出路径',
      storageSubtitle: '支持将模型权重、预设字库与导出文件集中存放到 E: 盘或外置磁盘，避免占用系统 C: 盘空间。',
      dataRootLabel: '应用数据根目录 (Data Root)',
      modelsDirLabel: '模型权重与字库目录 (Models & Presets)',
      cacheDirLabel: '临时渲染缓存目录 (Cache)',
      outputDirLabel: '默认手写稿输出目录 (Output)',
      browseBtn: '选择文件夹',
      savePathsBtn: '应用目录配置',
      pathsSaved: '目录配置已更新',
      diskSummary: '磁盘占用概览',
      appearanceHeading: '界面外观、语言与编辑器偏好',
      themeLabel: '色彩主题',
      themeLight: '浅色 (Daylight)',
      themeDark: '深色 (Obsidian)',
      themeSystem: '跟随系统',
      languageLabel: '界面语言 / Language',
      editorPrefsLabel: '代码编辑器偏好',
      fontSizeLabel: '编辑器字号',
      wordWrapLabel: '自动换行',
      autoRenderLabel: '修改参数时自动更新模拟预览',
      licensesHeading: '开源许可与数据声明',
      licensesSubtitle: 'Holograph Studio 严格遵循上游 Holograph 及各依赖项目的开源许可条款。',
      nonCommercialAlert: '重要提示：15 套预设字迹与 MathWriting 数学符号数据包采用 CC BY-NC-SA 4.0 协议，仅限非商业用途；使用预设字迹生成的页面同样适用非商业与署名条款。',
      copyBibtex: '复制学术引用 (BibTeX)',
      copied: '已复制',
    },
  },
  'en-US': {
    app: {
      name: 'Holograph Studio',
      subtitle: 'Neural Handwriting Typesetting Studio',
      navStudio: 'Studio',
      navHandwriting: 'My Handwriting',
      navSettings: 'Settings',
      renderAction: 'Render Pages',
      rendering: 'Rendering…',
      statusLive: 'Sidecar Live',
      statusStarting: 'Starting Engine…',
      statusError: 'Engine Error',
      statusOffline: 'Offline Preview',
      toggleSidebar: 'Toggle Document Sidebar',
      toggleInspector: 'Toggle Inspector Panel',
      toggleTheme: 'Toggle Light / Dark Theme',
    },
    sidebar: {
      documents: 'Documents',
      newDoc: 'New Doc',
      importFile: 'Import File',
      dropHint: 'Drop .md / .tex / .txt',
      templates: 'Course Templates',
      history: 'Recent Renders',
      noHistory: 'No render history yet',
      saved: 'Auto-saved',
      saving: 'Saving…',
      deleteDoc: 'Delete document',
      useTemplate: 'Create from template',
    },
    editor: {
      snippets: 'Snippets',
      chars: 'chars',
      lines: 'lines',
      diagnostics: 'Diagnostics',
      noErrors: 'No Markdown / LaTeX syntax errors detected',
      autoSaved: 'Auto-save active',
    },
    preview: {
      zoomIn: 'Zoom In',
      zoomOut: 'Zoom Out',
      fitWidth: 'Fit Width',
      fitPage: 'Fit Page',
      prevPage: 'Previous Page',
      nextPage: 'Next Page',
      exportBtn: 'Export',
      exportPdf: 'Export Vector PDF…',
      exportPng: 'Export Crisp PNG…',
      exportJpg: 'Export Paper Photo JPG…',
      exportAll: 'Export All Formats…',
      saveAsTitle: 'Export & Save As',
      saveAsFilenameLabel: 'File Name',
      saveAsDirLabel: 'Destination Folder',
      saveAsConfirm: 'Save Export',
      saveAsCancel: 'Cancel',
      revealLocation: 'Reveal in Folder',
      dragHeaderPill: 'Drag Header',
      snapLeft: 'Left Margin',
      snapCenter: 'Center',
      snapRight: 'Right Margin',
      snapTop: 'Header Baseline',
      offlineBannerTitle: 'Offline Simulation Preview',
      offlineBannerDesc: 'Local Python sidecar is not connected. Showing live paper, ink & layout preview; connect the engine for neural SDT strokes.',
      screenOnlyWarning: 'Dark paper templates only support iPad PNG & Vector PDF output. Photo/scan modes fall back to light stock.',
      readyStatus: 'Ready',
      renderingStatus: 'Typesetting with XeLaTeX & synthesizing strokes…',
      cancelRender: 'Cancel',
      exportedToast: 'Export prepared',
    },
    inspector: {
      handSection: 'Handwriting',
      presetsTab: '15 Presets',
      personalTab: 'Personal',
      managePersonal: 'Manage Hands →',
      noPersonalHands: 'No personal profiles yet. Create or import one in My Handwriting.',
      paperSection: 'Paper Template',
      catAll: 'All',
      catRuled: 'Ruled',
      catGrid: 'Grid & Dots',
      catSchool: 'School & Notes',
      catBlankDark: 'Blank & Dark',
      screenOnlyTag: 'Screen / PDF',
      penSection: 'Pen & Ink',
      inkColor: 'Ink Color',
      customColor: 'Custom Hex',
      penWidth: 'Stroke Width',
      realismSection: 'Realism & Layout',
      messyLabel: 'Messiness',
      messyTidy: 'Tidy (0)',
      messyNatural: 'Natural (1)',
      messyHurried: 'Hurried (3)',
      splitMessy: 'Separate text & math messiness',
      messyText: 'Text Messiness',
      messyMath: 'Math Messiness',
      strikeouts: 'Strikeout Ratio',
      figureStyle: 'TikZ Figure Style',
      figureFreehand: 'Freehand',
      figureRuler: 'Ruler Straight',
      headerLabel: 'First-Page Header',
      headerPlaceholder: 'e.g., Alice 20240101 Physics',
      headerPositionLabel: 'Header Position',
      headerAlignLeft: 'Left',
      headerAlignCenter: 'Center',
      headerAlignRight: 'Right',
      headerAlignCustom: 'Free Drag',
      headerDragHint: 'Drag the header directly anywhere on Page 1 preview',
      headerResetDefault: 'Reset Default',
      pageNumbers: 'Handwritten Page Numbers',
      maxPages: 'Max Page Limit',
      maxPagesUnlimited: 'Unlimited',
      seedLabel: 'Random Seed',
      randomizeSeed: 'Randomize seed',
      photoSection: 'Photo & Scan Studio',
      photoHint: 'Active in Photo, Scan & Scan App views',
      deskLabel: 'Desk Background',
      stockLabel: 'Paper Stock',
      deformLabel: 'Paper Deformation',
      lightLabel: 'Lighting',
      scanFilterLabel: 'Scan App Filter',
      scanColor: 'Color',
      scanGray: 'Grayscale',
      scanBw: 'B&W Crisp',
    },
    handwriting: {
      title: 'My Handwriting · Personal Hand Studio',
      subtitle: 'Build a personal hand profile from iPad notes or glyph sheets, and export .holograph-hand bundles across Windows & macOS.',
      importBundle: 'Import .holograph-hand',
      gpuReadyTitle: 'NVIDIA CUDA GPU Ready · Local Profiling Enabled',
      gpuReadyDesc: 'Build fast profiles or fine-tuned SDT models locally, then export .holograph-hand to render seamlessly on macOS or CPU laptops.',
      gpuUnavailableTitle: 'Render-Only Mode · No NVIDIA CUDA GPU Detected',
      gpuUnavailableDesc: 'CPU and Apple Silicon Macs render all 15 presets and imported personal hands effortlessly. Build on a Windows CUDA PC and import the .holograph-hand bundle here.',
      profilesHeading: 'Saved Personal Profiles',
      noProfiles: 'No personal profiles yet. Start a capture flow on the right or import a .holograph-hand archive.',
      useInStudio: 'Use in Studio',
      rename: 'Rename',
      pregenCjk: 'Pre-gen 3,500 CJK (Win→Mac)',
      pregenBusy: 'Generating…',
      exportBundle: 'Export Bundle',
      deleteProfile: 'Delete',
      calibrated: 'Calibrated',
      uncalibrated: 'Uncalibrated',
      createHeading: 'Create Personal Hand',
      flowPdfTitle: '1. Import iPad Notes PDF',
      flowPdfDesc: 'Reads GoodNotes, Notability & Apple Notes PDFs automatically (ignores highlighters). 300+ Chinese characters recommended.',
      flowPaperTitle: '2. Print & Scan Paper Sheet',
      flowPaperDesc: 'Generate a Short (~5 min) or Full (~15 min) glyph sheet, write by hand, and upload flat photos or scans in any order.',
      flowDigitalTitle: '3. Tablet PDF / Web Sheet JSON',
      flowDigitalDesc: 'Write on the blank PDF in an iPad notes app or open the HTML web sheet and import the filled PDF or stroke JSON.',
      profileNameLabel: 'Profile Name',
      profileNamePlaceholder: 'e.g., alice_notes (avoid / or preset_)',
      buildModeLabel: 'Build Mode',
      modeFastTitle: 'Fast Profile',
      modeFastDesc: 'No SDT fine-tuning (~3–5 min), ideal for quick setup',
      modeQualityTitle: 'High-Quality Fine-Tune',
      modeQualityDesc: 'Fine-tunes SDT Chinese model on GPU (~15–30 min), highest likeness',
      sheetSelectLabel: 'Collection Sheet Variant',
      exportSheetPdf: 'Generate Blank PDF Sheet',
      exportSheetWeb: 'Export Web Sheet (HTML)',
      uploadPdfHint: 'Click or drop one or more handwritten homework PDFs',
      uploadPhotoHint: 'Click to select filled sheet photos or scans (JPG / PNG / HEIC)',
      uploadDigitalHint: 'Click to select a filled tablet PDF or exported web sheet .json',
      selectedFiles: 'Selected files',
      startBuild: 'Build Hand Profile',
      building: 'Building Profile…',
      cancelBuild: 'Cancel Training',
      progressHeading: 'Build Progress & Live Logs',
      prereqTitle: 'Local Personal Hand Training Prerequisites',
      prereqGpu: 'NVIDIA CUDA GPU',
      prereqTorch: 'PyTorch CUDA Runtime',
      prereqModels: 'SDT & Character Recogniser Models',
      prereqReady: 'Ready',
      prereqMissing: 'Missing',
      goInstallMlPack: 'Install ML Extension Pack →',
      testInStudioCta: 'Test Render in Studio with This Hand →',
      privacyNote: 'Privacy: Your homework PDFs, glyph sheets, and profiles stay 100% local on your machine.',
    },
    settings: {
      title: 'Settings & Runtime Manager',
      tabRuntime: 'Runtime & Assets',
      tabStorage: 'Storage & Paths',
      tabAppearance: 'Appearance & Language',
      tabLicenses: 'Licenses & Attribution',
      runtimeHeading: 'Zero-Install Runtime Health Dashboard',
      runtimeSubtitle: 'Python sidecar, TinyTeX/XeLaTeX, and asset packs are isolated and managed automatically.',
      recheckHealth: 'Recheck Health',
      restartSidecar: 'Restart Sidecar',
      installAllMissing: 'Install All Missing Components',
      installingAll: 'Installing…',
      startEngineNow: 'Start Engine Now',
      installRepairPython: 'One-Click Install / Repair Engine',
      installTinytexBtn: 'One-Click Install TinyTeX',
      viewDiagnostics: 'View Startup Diagnostics',
      hideDiagnostics: 'Hide Diagnostics',
      sidecarRequiredHint: 'Start or install the Python Sidecar Engine above first',
      mirrorLabel: 'Download Source',
      mirrorCn: 'CN Mirror Acceleration',
      mirrorOfficial: 'Official (GitHub / PyTorch)',
      mirrorCustom: 'Custom Mirror',
      cancelInstall: 'Cancel Install',
      retryInstall: 'Retry Install',
      showInstallLogs: 'Show Live Install Logs',
      hideInstallLogs: 'Hide Install Logs',
      statusStarting: 'Starting…',
      statusError: 'Startup Error',
      clearCache: 'Clear Cache',
      openInOs: 'Reveal Folder',
      cardSidecar: 'Bundled Python Sidecar',
      cardTex: 'Bundled XeLaTeX (TinyTeX) & Pandoc',
      cardPresetPack: 'Preset Handwriting Data Pack (~210 MB)',
      cardMlPack: 'Optional ML / PyTorch CUDA + SDT Pack',
      statusHealthy: 'Ready',
      statusMissing: 'Not Installed',
      statusOptional: 'Optional',
      downloadOnline: 'Download & Verify',
      importOffline: 'Import Local .tar.gz',
      mirrorPlaceholder: 'Optional mirror URL (default: GitHub Releases)',
      installMlPack: 'Install / Configure ML Pack',
      storageHeading: 'Custom Storage, Cache & Output Directories',
      storageSubtitle: 'Keep large models, preset packs, and rendered files on your preferred drive (e.g. E:\\HolographData).',
      dataRootLabel: 'Data Root Directory',
      modelsDirLabel: 'Models & Preset Hands Directory',
      cacheDirLabel: 'Render Cache Directory',
      outputDirLabel: 'Default Output Directory',
      browseBtn: 'Browse…',
      savePathsBtn: 'Apply Directory Paths',
      pathsSaved: 'Directory settings saved',
      diskSummary: 'Storage Usage Summary',
      appearanceHeading: 'Appearance, Language & Editor Preferences',
      themeLabel: 'Color Theme',
      themeLight: 'Light (Daylight)',
      themeDark: 'Dark (Obsidian)',
      themeSystem: 'System',
      languageLabel: 'Interface Language',
      editorPrefsLabel: 'Code Editor Preferences',
      fontSizeLabel: 'Editor Font Size',
      wordWrapLabel: 'Soft Word Wrap',
      autoRenderLabel: 'Auto-update simulation preview on changes',
      licensesHeading: 'Open-Source Licenses & Attribution',
      licensesSubtitle: 'Holograph Studio honors all upstream code, model, and dataset licenses.',
      nonCommercialAlert: 'Important: The 15 preset hands and MathWriting symbol strokes are licensed under CC BY-NC-SA 4.0 (Non-Commercial). Pages written with preset hands inherit this non-commercial attribution term.',
      copyBibtex: 'Copy Citation (BibTeX)',
      copied: 'Copied',
    },
  },
};
