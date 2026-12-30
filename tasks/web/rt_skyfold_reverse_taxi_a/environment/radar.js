"use strict";

// The chart uses fictional shoreline geometry in the scope's 1920 × 855 reference frame.
// The navigation chart and every moving target share the same airport-centered projection.
window.SkyfoldRadar = (() => {
  const width = 1920;
  const height = 855;
  const center = [960, 427.5];
  const pxPerMile = 22.2;
  const tau = 2 * Math.PI;

  const coastlines = [
    [[184, -10], [196, 18], [214, 22], [225, 51], [212, 68], [213, 86], [235, 91], [195, 99],
      [178, 90], [191, 68], [185, 44], [190, 22], [178, -5]],
    [[220, -8], [232, 9], [269, 20], [305, 23], [337, 28], [369, 37], [395, 50], [403, 65],
      [423, 76], [457, 83], [478, 91], [490, 122], [508, 139], [509, 148], [523, 146], [537, 154],
      [545, 143], [555, 150], [578, 163], [603, 150], [627, 154], [653, 156], [679, 169],
      [699, 172], [718, 184], [738, 205], [758, 194], [779, 202], [795, 207], [814, 205],
      [839, 191], [860, 188], [887, 202], [904, 211], [921, 205], [953, 202], [981, 207],
      [999, 197], [1030, 204], [1065, 210], [1104, 222], [1133, 249], [1170, 266]],
    [[726, 105], [720, 116], [730, 123], [751, 132], [761, 145], [781, 156], [789, 173],
      [781, 184], [789, 195], [796, 218], [792, 228], [777, 235], [766, 254], [776, 275],
      [778, 291], [790, 309], [803, 335], [809, 356], [820, 372], [824, 383], [814, 404],
      [811, 435], [821, 468], [817, 487], [827, 503], [829, 520], [840, 546], [845, 566],
      [840, 579], [848, 592], [860, 596], [870, 616], [883, 618], [875, 602], [886, 595],
      [910, 601], [928, 616], [940, 634], [950, 652], [949, 673], [969, 695], [982, 717],
      [993, 734], [1005, 745], [1008, 769], [1021, 780], [1021, 803], [1033, 830], [1032, 861]],
    [[869, 452], [884, 448], [899, 463], [909, 472], [900, 489], [913, 505], [921, 516], [932, 527],
      [913, 527], [902, 541], [921, 548], [926, 563], [936, 569], [947, 561], [951, 544],
      [973, 548], [978, 565], [986, 580], [978, 589], [999, 602], [1004, 617], [1022, 627],
      [1024, 648], [1049, 655], [1065, 669], [1091, 678], [1099, 695], [1117, 700]],
    [[954, 141], [946, 152], [928, 158], [919, 169], [907, 182], [902, 201], [909, 220],
      [914, 245], [914, 260], [930, 272], [943, 276], [944, 289], [925, 287], [926, 299],
      [943, 307], [926, 314], [939, 327], [948, 350], [931, 357], [931, 371], [947, 381],
      [945, 390], [933, 395], [946, 404], [945, 416], [961, 428], [974, 442], [983, 451],
      [994, 454], [1003, 455], [1015, 449], [1023, 453], [1031, 446], [1043, 454], [1069, 457],
      [1085, 470], [1109, 463], [1124, 470], [1134, 470], [1135, 476], [1153, 484], [1169, 482],
      [1184, 498], [1192, 480], [1208, 488], [1214, 501], [1227, 510], [1242, 515], [1264, 518],
      [1274, 529], [1294, 535], [1312, 548], [1335, 556], [1360, 550], [1380, 560],
      [1397, 557], [1416, 563], [1442, 571], [1463, 565], [1485, 581], [1521, 575], [1542, 584]],
  ];

  const contours = [
    [[973, -6], [1120, 55], [1200, 94], [1280, 156], [1372, 214], [1406, 264], [1467, 318],
      [1516, 363], [1533, 423], [1558, 451], [1642, 478], [1691, 533], [1746, 550]],
    [[1134, -10], [1189, 35], [1264, 57], [1310, 108], [1393, 112], [1402, 151], [1484, 199],
      [1522, 236], [1519, 270], [1581, 291], [1625, 348], [1665, 385], [1672, 445], [1735, 481]],
    [[1290, -20], [1351, 25], [1416, 45], [1446, 28], [1490, 68], [1581, 92], [1638, 73],
      [1677, 127], [1702, 136], [1732, 186], [1737, 223], [1808, 257], [1828, 306]],
    [[1521, -10], [1575, 28], [1621, 36], [1667, 85], [1745, 104], [1806, 149], [1843, 194], [1923, 213]],
    [[850, 500], [875, 519], [879, 560], [922, 579], [925, 620], [956, 655], [978, 658],
      [994, 701], [1035, 743], [1083, 782], [1105, 829], [1154, 851]],
    [[907, 462], [938, 481], [955, 520], [991, 555], [996, 603], [1051, 624], [1080, 675],
      [1130, 711], [1157, 747], [1211, 780], [1263, 803], [1303, 852]],
    [[985, 495], [1028, 539], [1048, 570], [1112, 598], [1133, 642], [1187, 670], [1218, 723],
      [1280, 739], [1343, 791], [1415, 810], [1461, 853]],
    [[1118, 531], [1163, 572], [1223, 587], [1240, 633], [1313, 666], [1360, 708], [1425, 741],
      [1477, 798], [1518, 822], [1562, 848]],
    [[589, 131], [696, 161], [747, 206], [747, 237], [779, 266], [779, 316], [828, 371], [833, 425],
      [848, 474], [849, 517], [883, 557], [900, 583], [926, 610], [948, 646], [955, 679]],
    [[828, -10], [840, 29], [885, 57], [930, 79], [954, 119], [966, 154], [944, 187], [971, 209],
      [947, 230], [923, 250], [914, 284], [928, 306], [945, 347], [951, 391], [963, 424]],
    [[1052, 199], [1074, 216], [1089, 245], [1127, 264], [1138, 290], [1169, 312], [1188, 344],
      [1198, 387], [1220, 425], [1245, 448], [1266, 477], [1290, 516], [1329, 531], [1366, 535],
      [1392, 553], [1436, 535], [1487, 557], [1518, 573]],
  ];

  const airspace = [
    [[427, 400], [587, 181], [681, 242]],
    [[427, 400], [447, 475], [478, 573], [501, 675], [537, 782], [554, 856]],
    [[519, 479], [628, 465]], [[697, 626], [872, 492]], [[830, 734], [875, 627]],
    [[1115, 435], [1305, 446]], [[1093, 526], [1240, 625]], [[1053, 489], [1107, 524]],
    [[1512, 203], [1640, 154], [1776, 132], [1818, 120]],
    [[1756, 370], [1656, 298], [1910, 172]], [[1594, 517], [1730, 574]],
    [[1538, 631], [1703, 543], [1643, 712]], [[1573, 459], [1741, 453], [1856, 474]],
    [[1082, 242], [1444, 302], [1493, 371], [1470, 450]],
    [[683, 355], [825, 396], [1123, 479], [1361, 541]], [[1086, 260], [1281, 344], [1484, 363]],
    [[1603, 182], [1636, 172], [1667, 174]], [[1776, 148], [1813, 136], [1840, 160], [1827, 176],
      [1780, 184], [1776, 148]],
  ];
  const mapMarks = [
    [110, 115, "x"], [370, 208, "x"], [574, 56, "x"], [507, 256, "x"], [621, 302, "x"],
    [588, 404, "star", "NOLAN"], [675, 215, "star", "SELVY"], [757, 127, "x"], [734, 157, "ring"], [773, 248, "pad"],
    [842, 295, "star", "KESRI"], [796, 309, "star", "HAVIK"], [840, 209, "triangle"], [901, 163, "square"],
    [899, 240, "pad"], [959, 146, "triangle"], [1003, 118, "pad"], [1035, 52, "triangle"], [1042, 74, "x"],
    [1065, 88, "triangle"], [1084, 137, "square"], [1097, 213, "square"], [1136, 155, "star"],
    [1150, 129, "x"], [1229, 252, "pad"], [1202, 269, "square"], [1244, 206, "star"],
    [1312, 236, "star"], [1272, 295, "square"], [1338, 121, "x"], [1305, 345, "x"],
    [1399, 130, "line"], [1544, 18, "x"], [1546, 312, "x"], [1560, 490, "line"],
    [1606, 181, "star"], [1622, 25, "x"], [1636, 210, "line"], [1731, 155, "star"],
    [1806, 215, "x"], [1865, 52, "x"], [1896, 103, "ring"], [1867, 360, "line"],
    [1800, 605, "square"], [1731, 588, "x"], [1681, 689, "line"], [1583, 629, "pad"],
    [1619, 660, "ring"], [1508, 712, "pad"], [1519, 743, "square"], [1416, 687, "x"],
    [1364, 667, "star"], [1372, 605, "square"], [1453, 519, "x"], [1340, 489, "x"],
    [1305, 686, "star", "VERRO"], [1281, 567, "ring"], [1224, 615, "pad"], [1239, 614, "square"],
    [1123, 531, "ring"], [1128, 697, "ring"], [947, 589, "star", "HEDRA"], [865, 596, "ring"],
    [679, 533, "x"], [821, 759, "x"], [611, 758, "line"], [1165, 767, "line"],
    [1436, 812, "star"], [1462, 841, "line"], [1848, 845, "star"], [1877, 843, "star"],
  ];
  const navigationFixes = new Set(mapMarks.map(([, , , fix]) => fix).filter(Boolean));

  function line(ctx, coords, close = false) {
    if (coords.length < 2) return;
    ctx.beginPath();
    ctx.moveTo(...coords[0]);
    for (const point of coords.slice(1)) ctx.lineTo(...point);
    if (close) ctx.closePath();
    ctx.stroke();
  }

  function circle(ctx, x, y, radius, fill = false) {
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, tau);
    if (fill) ctx.fill();
    else ctx.stroke();
  }

  function seededNoise(seed) {
    let state = seed >>> 0;
    return () => {
      state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
      return state / 4294967296;
    };
  }

  function rough(points, jitter, spacing, seed) {
    const noise = seededNoise(seed);
    const result = [points[0]];
    for (let i = 1; i < points.length; i += 1) {
      const [x, y] = points[i - 1];
      const [ex, ey] = points[i];
      const parts = Math.max(1, Math.round(Math.hypot(ex - x, ey - y) / spacing));
      for (let piece = 1; piece < parts; piece += 1) {
        const t = piece / parts;
        result.push([x + t * (ex - x) + (noise() - .5) * jitter, y + t * (ey - y) + (noise() - .5) * jitter]);
      }
      result.push(points[i]);
    }
    return result;
  }

  const detailedCoast = coastlines.map((points, i) => rough(points, 7, 7, 99 + i));
  const detailedContours = contours.map((points, i) => rough(points, 28, 7, 129 + i));
  const terrainColors = [
    {fill: "rgba(0, 60, 77, .23)", edge: "#1b556c"},
    {fill: "rgba(14, 55, 65, .35)", edge: "#284850"},
    {fill: "rgba(24, 65, 68, .33)", edge: "#2d4e55"},
    {fill: "rgba(34, 73, 75, .34)", edge: "#34565b"},
  ];

  function contourBand(lower, upper = [], endBends = []) {
    const points = [...lower];
    if (endBends.length) {
      const join = rough([lower.at(-1), ...endBends, upper.at(-1)], 19, 10, 154);
      points.push(...join.slice(1, -1));
    }
    points.push(...[...upper].reverse());
    const path = new Path2D();
    path.moveTo(...points[0]);
    for (const point of points.slice(1)) path.lineTo(...point);
    path.closePath();
    return path;
  }

  // The lowlands follow the shore. The ridges connect the visible ends of neighboring contours.
  const westShore = detailedCoast[2].filter(([, y]) => y > 684);
  const eastShore = detailedCoast[4].slice(detailedCoast[4].findIndex(([x]) => x > 963));
  const centralRidge = rough([
    [896, -12], [913, 21], [947, 38], [961, 65], [998, 84], [987, 118],
    [1018, 143], [1020, 174], contours[10][0],
  ], 19, 9, 151);
  const northeastRidge = [
    [[1758, 526], [1752, 510], [1766, 494], [1742, 497]],
    [[1749, 456], [1772, 447], [1768, 430], [1801, 420], [1791, 386], [1831, 359], [1820, 332]],
    [[1853, 295], [1847, 281], [1879, 264], [1893, 240], [1916, 233]],
  ];
  const southernRidge = [
    [[861, 479], [878, 478], [871, 462], [886, 451]],
    [[936, 450], [949, 472], [966, 479], [971, 489]],
    [[1026, 498], [1038, 514], [1068, 503], [1094, 520]],
  ];
  const terrainBands = [[
    contourBand([...detailedContours[8], ...westShore, [557, 866], [427, 400], [587, 181]]),
    contourBand([...detailedContours[9], ...eastShore], [...centralRidge, ...detailedContours[10].slice(1)]),
  ]];
  const southernContours = detailedContours.slice(4, 8).map(points => [...points].reverse());
  for (let level = 0; level < 3; level += 1) {
    terrainBands.push([
      contourBand(detailedContours[level], detailedContours[level + 1], northeastRidge[level]),
      contourBand(southernContours[level], southernContours[level + 1], southernRidge[level]),
    ]);
  }

  function showTerrain(state, view) {
    return view.layers.fixes || view.layers.star || view.layers.sid || state.warp > 1 ||
      (view.stripOpen && !view.selected) || view.tutorial;
  }

  function configure(canvas, rect) {
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    const targetWidth = Math.round(rect.width * ratio);
    const targetHeight = Math.round(rect.height * ratio);
    if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
      canvas.width = targetWidth;
      canvas.height = targetHeight;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, rect.width, rect.height);
    return ctx;
  }

  function projection(rect, view) {
    const scale = Math.min(rect.width / width, rect.height / height) * view.zoom;
    const cx = rect.width / 2 + view.panX;
    const cy = rect.height / 2 + view.panY;
    return {
      scale, cx, cy,
      screen: (x, y) => [cx + x * pxPerMile * scale, cy - y * pxPerMile * scale],
      physical: (x, y) => [(x - cx) / (pxPerMile * scale), (cy - y) / (pxPerMile * scale)],
    };
  }

  function mark(ctx, x, y, kind) {
    ctx.save();
    ctx.translate(x, y);
    if (kind === "star") {
      const verts = [[0,-10],[2,-3],[11,0],[2,3],[0,10],[-2,3],[-11,0],[-2,-3]];
      line(ctx, verts, true);
      circle(ctx, 0, 0, 2);
    } else if (kind === "pad") {
      circle(ctx, 0, 0, 8);
      ctx.font = "16px Scope Mono";
      ctx.fillText("H", -5, 5);
    } else if (kind === "x") {
      line(ctx, [[-10, -6], [10, 6]]);
      line(ctx, [[-6, 9], [6, -9]]);
    } else if (kind === "square") {
      ctx.strokeRect(-4, -4, 8, 8);
    } else if (kind === "ring") {
      circle(ctx, 0, 0, 8);
    } else if (kind === "triangle") {
      line(ctx, [[-7, 6], [0, -7], [7, 6]], true);
    } else {
      line(ctx, [[-12, 3], [12, -3]]);
    }
    ctx.restore();
  }

  function mapProjection(ctx, proj, state, terrain, showFixes) {
    ctx.translate(proj.cx, proj.cy);
    ctx.scale(proj.scale, proj.scale);
    ctx.translate(-center[0], -center[1]);
    const high = state.settings.theme === "High Contrast";
    if (state.airport.id !== "XFHB") {
      const turn = (state.airport.chart_seed % 51 - 25) / 100;
      ctx.save();
      ctx.translate(...center);
      ctx.rotate(turn);
      ctx.translate(-center[0], -center[1]);
    }
    if (terrain) {
      for (const [level, bands] of terrainBands.entries()) {
        ctx.fillStyle = terrainColors[level].fill;
        for (const band of bands) ctx.fill(band);
      }
    }
    ctx.strokeStyle = high ? "#457b82" : "#294e57";
    ctx.fillStyle = ctx.strokeStyle;
    ctx.lineWidth = 1.35;
    for (const points of detailedCoast) line(ctx, points);
    airspace.forEach((points, i) => {
      ctx.setLineDash(i >= 9 && i <= 15 ? [11, 12] : []);
      line(ctx, points);
      if (i === 12 || i === 13) {
        ctx.setLineDash([]);
        const [from, to] = points;
        for (let f = 0; f < 1; f += .07) {
          const x = from[0] + f * (to[0] - from[0]);
          const y = from[1] + f * (to[1] - from[1]);
          line(ctx, [[x - 1, y + 5], [x + 1, y - 5]]);
        }
      }
    });
    ctx.setLineDash([]);
    for (const [x, y, kind, fix] of mapMarks) {
      // The named layer places these symbols at their routable coordinates.
      if (!showFixes || !fix) mark(ctx, x, y, kind);
    }
    if (terrain) {
      ctx.lineWidth = .85;
      for (let i = 0; i < detailedContours.length; i += 1) {
        ctx.strokeStyle = i >= 8 ? "#1b556c" : "#284850";
        line(ctx, detailedContours[i]);
      }
    }
    if (state.airport.id !== "XFHB") ctx.restore();
  }

  function runwayProjection(ctx, state, view, proj) {
    ctx.strokeStyle = "#31565f";
    ctx.fillStyle = "#527982";
    ctx.lineWidth = 1.25;
    const active = new Set(state.airport.preferred_arrivals);
    for (const runway of Object.values(state.airport.runways)) {
      const [x, y] = proj.screen(runway.x, runway.y);
      const opposite = state.airport.runways[runway.reciprocal];
      const [ex, ey] = proj.screen(opposite.x, opposite.y);
      if (runway.id < runway.reciprocal) {
        ctx.save();
        ctx.translate(x, y);
        const angle = Math.atan2(ey - y, ex - x);
        ctx.rotate(angle);
        const length = Math.hypot(ex - x, ey - y);
        if (view.layers.fixes) {
          ctx.fillStyle = "#7d9090";
          ctx.fillRect(0, -3.5, length, 7);
        } else {
          ctx.strokeRect(0, -2.3, length, 4.6);
        }
        ctx.restore();
      }
      if (active.has(runway.id)) {
        const angle = runway.heading * Math.PI / 180;
        const distal = proj.screen(runway.x - 25 * Math.sin(angle), runway.y - 25 * Math.cos(angle));
        ctx.setLineDash([13, 9]);
        line(ctx, [[x, y], distal]);
        ctx.setLineDash([]);
        for (let radius = 2; radius < 25.5; radius += 1) {
          const mid = proj.screen(runway.x - radius * Math.sin(angle), runway.y - radius * Math.cos(angle));
          const dx = Math.cos(angle) * (radius % 5 ? 6 : 13);
          const dy = Math.sin(angle) * (radius % 5 ? 6 : 13);
          line(ctx, [[mid[0] - dx, mid[1] - dy], [mid[0] + dx, mid[1] + dy]]);
        }
      }
      if (view.layers.fixes) {
        const angle = runway.heading * Math.PI / 180;
        const label = proj.screen(runway.x - 1.8 * Math.sin(angle), runway.y - 1.8 * Math.cos(angle));
        ctx.font = "16px Scope Mono";
        ctx.fillText(runway.id, label[0] - 12, label[1] + 6);
      }
    }
  }

  function procedureProjection(ctx, state, view, proj) {
    const [ax, ay] = proj.screen(0, 0);
    const airport = state.airport;
    const guides = Object.values(airport.procedures);
    ctx.lineWidth = 1.4;
    ctx.setLineDash([1, 15]);
    ctx.lineCap = "round";
    let sidLabels = 0;
    const placed = [];
    for (const [index, procedure] of guides.entries()) {
      const sid = procedure.kind === "SID";
      if (!(sid ? view.layers.sid : view.layers.star)) continue;
      const points = procedure.fixes.map(fix => proj.screen(...airport.fixes[fix]));
      const edge = sid ? points.at(-1) : points[0];
      const spread = 1.85 + (index % 3) * .23;
      const extension = [ax + (edge[0] - ax) * spread, ay + (edge[1] - ay) * spread];
      ctx.strokeStyle = sid ? "#3b7e91" : "#d28779";
      line(ctx, sid ? [[ax, ay], ...points, extension] : [extension, ...points, [ax, ay]]);
      if (sid && sidLabels < 6) {
        const mid = points[Math.min(points.length - 1, 1)];
        const x = mid[0] - 58;
        const y = mid[1] + 22 + (index % 3) * 18;
        const label = {x, y: y - 19, w: 155, h: 24};
        if (x > 240 && y > 60 && !placed.some(other => boxesOverlap(label, other))) {
          ctx.fillStyle = "#4b8694";
          ctx.font = "italic 19px Scope Mono";
          ctx.fillText(`${procedure.id}.${procedure.fixes.at(-1)}`, x, y);
          sidLabels += 1;
          placed.push(label);
        }
      }
    }
    ctx.setLineDash([]);
    ctx.lineCap = "butt";
  }

  function rings(ctx, state, proj) {
    const rings = state.settings.rings;
    if (rings === "Off") return;
    const step = rings === "10 nm" ? 10 : 5;
    for (let radius = step; radius <= 55; radius += step) {
      ctx.strokeStyle = radius <= 15 ? "#2b5058" : "#1f3940";
      ctx.lineWidth = radius === 15 ? 1.6 : 1.2;
      circle(ctx, proj.cx, proj.cy, radius * pxPerMile * proj.scale);
    }
  }

  function drawScale(ctx, rect, proj, terrain, scopeColor) {
    const right = rect.width - 52;
    const top = 16;
    const length = Math.min(150, pxPerMile * 3 * proj.scale);
    const miles = Math.min(3, 150 / (pxPerMile * proj.scale));
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = "#e7eeed";
    ctx.fillStyle = "#e7eeed";
    line(ctx, [[right - length, top], [right - length, top + 7], [right, top + 7], [right, top]]);
    ctx.font = "16px Scope Mono";
    ctx.textAlign = "center";
    ctx.fillText(`${miles < 3 ? miles.toFixed(1) : 3} nm`, right - length / 2, top + 32);
    ctx.textAlign = "start";
    if (terrain) {
      const left = right - 344;
      for (const [index, color] of terrainColors.entries()) {
        const x = left + index * 46;
        ctx.fillStyle = scopeColor;
        ctx.fillRect(x, top, 43, 7);
        ctx.fillStyle = color.fill;
        ctx.fillRect(x, top, 43, 7);
        ctx.strokeStyle = color.edge;
        ctx.strokeRect(x, top, 43, 7);
      }
      ctx.fillStyle = "#4b6b71";
      ctx.fillText("MSL", left + 4, 45);
      ctx.fillText("3000′", left + 137, 45);
    }
  }

  const boxesOverlap = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;

  function compass(ctx, rect) {
    const cx = rect.width / 2;
    const cy = rect.height / 2;
    // The four rows of the weather readout occupy this corner of the scope.
    const weather = {x: 12, y: 11, w: 208, h: 100};
    ctx.strokeStyle = "#315862";
    ctx.fillStyle = "#386371";
    ctx.font = "16px Scope Mono";
    ctx.textAlign = "center";
    for (let heading = 0; heading < 360; heading += 1) {
      const angle = heading * Math.PI / 180;
      const dx = Math.sin(angle);
      const dy = -Math.cos(angle);
      const distance = Math.min(Math.abs(cx / dx), Math.abs(cy / dy));
      const cap = [cx + dx * distance, cy + dy * distance];
      const major = heading % 10 === 0;
      const length = major ? 23 : heading % 5 === 0 ? 17 : 11;
      const tail = [cap[0] - dx * length, cap[1] - dy * length];
      ctx.lineWidth = major ? 1.5 : 1;
      line(ctx, [cap, tail]);
      if (major) {
        const label = String(heading || 360).padStart(3, "0");
        const x = tail[0] - dx * 20;
        const y = tail[1] - dy * 10 + 5;
        const metrics = ctx.measureText(label);
        const box = {
          x: x - metrics.actualBoundingBoxLeft,
          y: y - metrics.actualBoundingBoxAscent,
          w: metrics.actualBoundingBoxLeft + metrics.actualBoundingBoxRight,
          h: metrics.actualBoundingBoxAscent + metrics.actualBoundingBoxDescent,
        };
        if (!boxesOverlap(box, weather)) ctx.fillText(label, x, y);
      }
    }
    ctx.textAlign = "start";
  }

  function renderMap(canvas, rect, state, view, proj) {
    const ctx = configure(canvas, rect);
    const scopeColor = state.settings.theme === "High Contrast" ? "#101b1e" : "#12262a";
    const terrain = showTerrain(state, view);
    ctx.fillStyle = scopeColor;
    ctx.fillRect(0, 0, rect.width, rect.height);
    ctx.save();
    mapProjection(ctx, proj, state, terrain, view.layers.fixes);
    ctx.restore();
    rings(ctx, state, proj);
    procedureProjection(ctx, state, view, proj);
    runwayProjection(ctx, state, view, proj);
    if (view.layers.fixes) {
      const markerColor = "#47727b";
      ctx.strokeStyle = markerColor;
      ctx.lineWidth = 1.35;
      ctx.font = "20px Scope Mono";
      ctx.textAlign = "center";
      for (const [label, loc] of Object.entries(state.airport.fixes)) {
        const [x, y] = proj.screen(...loc);
        ctx.fillStyle = markerColor;
        if (navigationFixes.has(label)) {
          mark(ctx, x, y, "star");
        } else {
          ctx.beginPath();
          ctx.moveTo(x, y - 6);
          ctx.lineTo(x + 6, y + 5);
          ctx.lineTo(x - 6, y + 5);
          ctx.fill();
        }
        ctx.save();
        ctx.strokeStyle = scopeColor;
        ctx.lineWidth = 3;
        ctx.strokeText(label, x, y + 25);
        ctx.fillStyle = "#9ebbc0";
        ctx.fillText(label, x, y + 25);
        ctx.restore();
      }
      ctx.textAlign = "start";
    }
    if (view.selected) compass(ctx, rect);
    drawScale(ctx, rect, proj, terrain, scopeColor);
  }

  const cfg = {lineHeight: 25, size: 20};
  const directions = {
    1: [-1, 1], 2: [0, 1], 3: [1, 1], 4: [-1, 0], 5: [0, -.25],
    6: [1, 0], 7: [-1, -1], 8: [0, -1], 9: [1, -1],
  };

  function trackBlock(ctx, view, flight, live, x, y, chosen, severity, used, rect) {
    let primary = flight.callsign + (["H", "J"].includes(flight.wake) ? ` ${flight.wake}` : "");
    let secondary = String(Math.round(live.altitude / 100)).padStart(3, "0") + " " + String(Math.round(live.groundspeed / 10)).padStart(2, "0");
    if (flight.scratch) secondary = flight.scratch + "  " + secondary;
    const approachOrHold = ["approach_armed", "established", "holding"].includes(flight.status);
    const ground = ["parked", "taxiing", "hold_short", "rolling"].includes(flight.status);
    if (approachOrHold) {
      primary += flight.status === "holding" ? " HOLD" : ` ${flight.runway}`;
      if (flight.status === "established") primary += " ILS";
    }
    const showType = flight.category === "arrival"
      ? view.layers.fixes || (view.dialog && live.x > 20)
      : flight.category === "departure" && ground && view.layers.fixes;
    if (showType && !approachOrHold && !chosen && !flight.scratch) {
      secondary = `${flight.airport.slice(1)} ${flight.model}`;
    }
    const primaryFont = `${ground ? 18 : cfg.size}px Scope Mono`;
    const secondaryFont = `${ground ? 18 : 24}px Scope Mono`;
    ctx.font = secondaryFont;
    const secondWidth = ctx.measureText(secondary).width;
    ctx.font = primaryFont;
    const extent = Math.max(ctx.measureText(primary).width, secondWidth);
    const [dx, dy] = directions[flight.leader[0]] || directions[8];
    const length = 8 + 9 * flight.leader[1];
    const boxAt = (left, top) => ({x: left, y: top, w: extent + 5, h: 48});
    const candidates = [
      boxAt(x + dx * length - (dx === 0 ? extent * .48 : dx < 0 ? extent + 10 : 0),
        y + dy * length - (dy <= 0 ? 47 : 0)),
      boxAt(x - extent - 30, y - 57),
      boxAt(x + 36, y - 78),
      boxAt(x - extent - 21, y + 24),
      boxAt(x + 24, y + 19),
      boxAt(x + 45, y - 122),
      boxAt(x - extent / 2, y + 60),
    ];
    const bounds = {x: 10, y: 7, w: rect.width - 42, h: rect.height - 30};
    const fits = box => box.x >= bounds.x && box.y >= bounds.y &&
      box.x + box.w <= bounds.x + bounds.w && box.y + box.h <= bounds.y + bounds.h;
    const available = option => fits(option) && !used.some(other => boxesOverlap(option, other));
    let box = candidates.find(available);
    for (let distance = 96; !box && distance <= 320; distance += 56) {
      box = [
        boxAt(x - extent - distance, y - 48),
        boxAt(x + distance, y - 48),
        boxAt(x - extent / 2, y - distance - 48),
        boxAt(x - extent / 2, y + distance),
        boxAt(x - extent - distance, y + 14),
        boxAt(x + distance, y + 14),
      ].find(available);
    }
    box ??= candidates.find(fits) || candidates[0];
    used.push(box);
    const baseline = box.y + 17;
    const top = box.y + 39 < y;
    const endX = Math.max(box.x + 3, Math.min(box.x + extent - 3, x));
    const endY = top ? box.y + 46 : box.y + 2;
    const color = severity === "warning" ? "#ff8373" : severity === "notice" ? "#f0ca85" : "#f4f7f6";
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 1.35;
    line(ctx, [[x, y], [endX, endY]]);
    ctx.fillText(primary, box.x, baseline);
    ctx.font = secondaryFont;
    ctx.fillText(secondary, box.x, baseline + cfg.lineHeight);
  }

  function paths(ctx, state, view, proj, flight, live, chosen) {
    if (state.settings.projected === "Never" || (!chosen && state.settings.projected !== "All")) return;
    const start = proj.screen(live.x, live.y);
    const route = flight.hold ? [flight.hold.fix] : flight.route_mode === "route" ? flight.route :
      (flight.status === "parked" || flight.status === "hold_short" || flight.status === "taxiing") ? flight.filed_route : [];
    ctx.strokeStyle = chosen ? "#4b8999" : "#33646d";
    ctx.lineWidth = chosen ? 2.8 : 1.2;
    const airport = state.airport;
    if (route.length) {
      line(ctx, [start, ...route.map(fix => proj.screen(...airport.fixes[fix]))]);
    } else {
      const angle = (flight.target_heading ?? live.heading) * Math.PI / 180;
      const minutes = state.settings.ptl.split("–").map(Number);
      const points = minutes.map(t => proj.screen(live.x + Math.sin(angle) * (live.groundspeed * t / 60),
        live.y + Math.cos(angle) * (live.groundspeed * t / 60)));
      line(ctx, [start, ...points]);
      for (const pt of points) circle(ctx, ...pt, 2);
    }
  }

  function renderTracks(canvas, rect, state, view, proj, targetLayer) {
    const ctx = configure(canvas, rect);
    const existing = new Map([...targetLayer.children].map(node => [node.dataset.aircraftTarget, node]));
    const severity = new Map();
    for (const [pair, level] of Object.entries(state.conflicts)) {
      for (const callsign of pair.split("/")) {
        if (severity.get(callsign) !== "warning") severity.set(callsign, level === "notice" ? "notice" : "warning");
      }
    }
    const occupied = [
      {x: 0, y: 0, w: 256, h: 112}, {x: rect.width - 127, y: 0, w: 127, h: 58},
    ];
    if (showTerrain(state, view) && !view.stripOpen) occupied.push({x: rect.width - 400, y: 0, w: 188, h: 54});
    const visibleEdge = rect.width - (view.stripOpen ? Math.min(600, rect.width * .43) + 20 : 15);
    const drawing = [];
    for (const flight of state.flights) {
      const live = state.radar[flight.callsign];
      if (!live) continue;
      const [x, y] = proj.screen(live.x, live.y);
      if (x < 3 || x > rect.width - 3 || y < 3 || y > rect.height - 3) continue;
      const selected = view.selected === flight.callsign;
      paths(ctx, state, view, proj, flight, live, selected);
      const status = severity.get(flight.callsign);
      const halo = flight.halo ?? (status === "warning" ? 3 : null);
      if (halo) {
        ctx.strokeStyle = status === "warning" ? "#e58173" : "#9dd3d5";
        ctx.lineWidth = 1.4;
        circle(ctx, x, y, halo * pxPerMile * proj.scale);
      }
      for (let index = 0; index < live.trail.length; index += 1) {
        const point = proj.screen(...live.trail[index]);
        if (Math.hypot(point[0] - x, point[1] - y) < 7) continue;
        ctx.fillStyle = `rgba(212,226,226,${.25 + index * .075})`;
        circle(ctx, ...point, 2.5, true);
      }
      if (flight.status === "established" && state.settings.separation_indicator !== "Off") {
        const hdg = live.heading * Math.PI / 180;
        const point = proj.screen(live.x - Math.sin(hdg) * 3, live.y - Math.cos(hdg) * 3);
        ctx.strokeStyle = "#a0cbd199";
        ctx.lineWidth = 1.4;
        line(ctx, [point, [point[0] + 7 * Math.cos(hdg), point[1] + 7 * Math.sin(hdg)]]);
        line(ctx, [point, [point[0] - 7 * Math.cos(hdg), point[1] - 7 * Math.sin(hdg)]]);
      }
      ctx.fillStyle = status === "warning" ? "#ff8877" : "#f8fbfb";
      circle(ctx, x, y, 5.6, true);
      drawing.push([flight, live, x, y, selected, status]);

      let hit = existing.get(flight.callsign);
      existing.delete(flight.callsign);
      if (!hit) {
        hit = document.createElement("button");
        hit.type = "button";
        hit.className = "radar-hit";
        hit.dataset.aircraftTarget = flight.callsign;
        hit.setAttribute("aria-label", `Select radar target ${flight.callsign}`);
        targetLayer.append(hit);
      }
      hit.style.left = `${x}px`;
      hit.style.top = `${y}px`;
      hit.style.zIndex = selected ? "2" : "1";
      hit.hidden = x > visibleEdge;
    }
    for (const hit of existing.values()) hit.remove();
    // Label the air tracks first so that closely-spaced parked traffic does not hide a moving target.
    drawing.sort((a, b) => (b[1].speed > 5) - (a[1].speed > 5));
    for (const row of drawing) trackBlock(ctx, view, ...row, occupied, rect);
  }

  function create(map, tracks, targetLayer) {
    let priorMap = "";
    return (state, view) => {
      const rect = tracks.getBoundingClientRect();
      const proj = projection(rect, view);
      const mapKey = JSON.stringify([rect.width, rect.height, state.airport.id, state.settings.theme, state.settings.rings,
        state.warp, view.zoom, view.panX, view.panY, view.layers, !!view.selected, view.stripOpen, view.tutorial]);
      if (mapKey !== priorMap) {
        renderMap(map, rect, state, view, proj);
        priorMap = mapKey;
      }
      renderTracks(tracks, rect, state, view, proj, targetLayer);
      return proj;
    };
  }

  function drawIcon(canvas) {
    const ctx = canvas.getContext("2d");
    ctx.strokeStyle = "#8b9291";
    ctx.fillStyle = "#8b9291";
    ctx.lineWidth = 1.4;
    for (const radius of [5, 8, 11]) {
      ctx.beginPath();
      ctx.arc(15, 15, radius, .12, 5.59);
      ctx.stroke();
    }
    line(ctx, [[15, 15], [25, 9]]);
    circle(ctx, 15, 15, 1.5, true);
  }

  return {create, drawIcon};
})();
