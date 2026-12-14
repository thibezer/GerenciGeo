/**
 * Motor de Cálculos Cartográficos e Geodésicos do GerenciGeo
 * Projeções SIRGAS 2000 UTM, azimutes, distâncias, área de Gauss (Shoelace)
 * e avaliação de conformidade segundo a Norma Técnica para Georreferenciamento de Imóveis Rurais (INCRA 3ª Edição).
 */

// Tolerâncias normativas do INCRA (NTGIR 3ª Edição) em metros
export const TOLERANCIA_INCRA = {
  M: 0.10, // Marco materializado (tipo M) - tolerância de até 0.10m
  V: 0.50, // Vértice não materializado / virtual (tipo V) - tolerância de até 0.50m
  P: 3.00, // Limite natural não materializado (tipo P) - tolerância de até 3.00m
  B: 0.10  // Base de apoio
} as const;

/**
 * Zona UTM (1–60) natural de uma longitude.
 */
export const zonaUtmDaLongitude = (lon: number): number => {
  const z = Math.floor((lon + 180) / 6) + 1;
  return Math.min(60, Math.max(1, z));
};

/**
 * Converte coordenadas Latitude/Longitude para UTM SIRGAS 2000 (elipsoide GRS80).
 * `zonaForcada` projeta no fuso UTM escolhido; se omitido, calcula o fuso natural a partir da longitude.
 */
export const latLonToUTM = (lat: number, lon: number, zonaForcada?: number): { e: number; n: number; zone: number } => {
  const sa = 6378137.0;
  const f = 1 / 298.257222101; // Elipsoide GRS80 (SIRGAS 2000)
  const sb = sa * (1 - f);
  const e2cuadrado = (sa * sa - sb * sb) / (sb * sb);
  const c = (sa * sa) / sb;

  const latRad = (lat * Math.PI) / 180;
  const lonRad = (lon * Math.PI) / 180;

  const zone = zonaForcada && zonaForcada >= 1 && zonaForcada <= 60
    ? zonaForcada
    : zonaUtmDaLongitude(lon);
  const lonSMRad = (((zone - 1) * 6 - 180 + 3) * Math.PI) / 180;

  const deltaLon = lonRad - lonSMRad;

  const A = Math.cos(latRad) * Math.sin(deltaLon);
  const xi = 0.5 * Math.log((1 + A) / (1 - A));
  const eta = Math.atan(Math.tan(latRad) / Math.cos(deltaLon)) - latRad;

  const nu = c / Math.sqrt(1 + e2cuadrado * Math.cos(latRad) * Math.cos(latRad));
  const zeta = (e2cuadrado / 2) * xi * xi * Math.cos(latRad) * Math.cos(latRad);
  const A1 = Math.sin(2 * latRad);
  const A2 = A1 * Math.cos(latRad) * Math.cos(latRad);
  const J2 = latRad + A1 / 2;
  const J4 = (3 * J2 + A2) / 4;
  const J6 = (5 * J4 + A2 * Math.cos(latRad) * Math.cos(latRad)) / 3;

  const alpha = (3 / 4) * e2cuadrado;
  const beta = (5 / 3) * alpha * alpha;
  const gama = (35 / 27) * alpha * alpha * alpha;

  const Bm = 0.9996 * c * (latRad - alpha * J2 + beta * J4 - gama * J6);

  const e = xi * nu * 0.9996 * (1 + zeta / 3) + 500000;
  let n = eta * nu * 0.9996 * (1 + zeta) + Bm;

  if (n < 0) {
    n = n + 10000000;
  }

  return { e, n, zone };
};

/**
 * Calcula o erro horizontal bidimensional Sigma P: σP = √(σE² + σN²)
 */
export const calcularSigmaHorizontal = (sigmaE: number, sigmaN: number): number => {
  return Math.hypot(sigmaE || 0, sigmaN || 0);
};

/**
 * Calcula o erro linear tridimensional Sigma 3D: σ3D = √(σE² + σN² + σH²)
 */
export const calcularSigma3D = (sigmaE: number, sigmaN: number, sigmaH: number): number => {
  const e = sigmaE || 0;
  const n = sigmaN || 0;
  const h = sigmaH || 0;
  return Math.sqrt(e * e + n * n + h * h);
};

/**
 * Avalia a precisão horizontal do vértice perante a norma INCRA.
 */
export const avaliarToleranciaIncra = (
  tipoPonto: string,
  sigmaHorizontal: number
): { conforme: boolean; limite: number; diferenca: number } => {
  const tipoUpper = (tipoPonto || 'V').toUpperCase();
  const limite = TOLERANCIA_INCRA[tipoUpper as keyof typeof TOLERANCIA_INCRA] ?? 0.50;
  const conforme = sigmaHorizontal <= limite;
  const diferenca = sigmaHorizontal - limite;

  return { conforme, limite, diferenca };
};

/**
 * Formata um azimute em formato sexagesimal profissional: G° M' S.ss"
 */
export const formatarAzimuteDMS = (grausDecimais: number, casasSegundos = 2): string => {
  let gDec = grausDecimais % 360;
  if (gDec < 0) gDec += 360;

  const d = Math.floor(gDec);
  const minResto = (gDec - d) * 60;
  const m = Math.floor(minResto);
  const s = (minResto - m) * 60;

  const pad = (n: number) => (n < 10 ? `0${n}` : `${n}`);
  const larguraSeg = casasSegundos > 0 ? casasSegundos + 3 : 2;
  const sFormatado = s.toFixed(casasSegundos).padStart(larguraSeg, '0');

  return `${pad(d)}° ${pad(m)}' ${sFormatado}"`;
};

/**
 * Calcula distância euclidiana plana e azimute topográfico a partir de coordenadas UTM.
 */
export const calcularDistanciaAzimute = (
  p1: { e: number; n: number },
  p2: { e: number; n: number }
): { distancia: number; azimuteDec: number; azimuteFormatado: string } => {
  const de = p2.e - p1.e;
  const dn = p2.n - p1.n;

  const distancia = Math.hypot(de, dn);
  let rad = Math.atan2(de, dn);
  let deg = (rad * 180) / Math.PI;
  if (deg < 0) deg += 360;

  return {
    distancia: Math.round(distancia * 1000) / 1000,
    azimuteDec: Math.round(deg * 10000) / 10000,
    azimuteFormatado: formatarAzimuteDMS(deg)
  };
};

/**
 * Calcula a área e perímetro de uma poligonal fechada via Fórmulas de Gauss (Shoelace Algorithm).
 */
export const calcularAreaGaussShoelace = (
  pontos: Array<{ e: number; n: number }>
): { areaM2: number; areaHa: number; perimetroM: number } => {
  const n = pontos.length;
  if (n < 3) {
    return { areaM2: 0, areaHa: 0, perimetroM: 0 };
  }

  let somaGauss = 0;
  let perimetro = 0;

  for (let i = 0; i < n; i++) {
    const atual = pontos[i];
    const proximo = pontos[(i + 1) % n];

    somaGauss += atual.e * proximo.n - proximo.e * atual.n;
    perimetro += Math.hypot(proximo.e - atual.e, proximo.n - atual.n);
  }

  const areaM2 = Math.abs(somaGauss) / 2;
  const areaHa = areaM2 / 10000;

  return {
    areaM2: Math.round(areaM2 * 1000) / 1000,
    areaHa: Math.round(areaHa * 10000) / 10000,
    perimetroM: Math.round(perimetro * 1000) / 1000
  };
};

/**
 * Calcula a distância geodésica aproximada (Haversine, raio médio 6.371 km) em metros.
 */
export const calcularDistanciaHaversineMetros = (
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): number => {
  const R = 6371000;
  const f1 = (lat1 * Math.PI) / 180;
  const f2 = (lat2 * Math.PI) / 180;
  const df = ((lat2 - lat1) * Math.PI) / 180;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(df / 2) * Math.sin(df / 2) +
    Math.cos(f1) * Math.cos(f2) * Math.sin(dl / 2) * Math.sin(dl / 2);
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
};

/**
 * Calcula distância elipsoidal (m) e azimute direto (graus) no elipsoide GRS80 (SIRGAS 2000)
 * pelo método inverso de Vincenty, em paridade com pyproj.Geod(ellps="GRS80").
 */
export const calcularGeodesicaGRS80 = (
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): { distanciaM: number; azimuteDec: number } => {
  if (lat1 === lat2 && lon1 === lon2) {
    return { distanciaM: 0, azimuteDec: 0 };
  }

  const a = 6378137.0;
  const f = 1 / 298.257222101;
  const b = a * (1 - f);

  const phi1 = (lat1 * Math.PI) / 180;
  const phi2 = (lat2 * Math.PI) / 180;
  const U1 = Math.atan((1 - f) * Math.tan(phi1));
  const U2 = Math.atan((1 - f) * Math.tan(phi2));
  const L = ((lon2 - lon1) * Math.PI) / 180;

  const sinU1 = Math.sin(U1);
  const cosU1 = Math.cos(U1);
  const sinU2 = Math.sin(U2);
  const cosU2 = Math.cos(U2);

  let lambda = L;
  let lambdaP = 0;
  let iter = 0;
  let sinSigma = 0;
  let cosSigma = 0;
  let sigma = 0;
  let sinAlpha = 0;
  let cos2Alpha = 0;
  let cos2SigmaM = 0;

  while (Math.abs(lambda - lambdaP) > 1e-12 && iter < 200) {
    iter++;
    const sinLambda = Math.sin(lambda);
    const cosLambda = Math.cos(lambda);
    sinSigma = Math.hypot(
      cosU2 * sinLambda,
      cosU1 * sinU2 - sinU1 * cosU2 * cosLambda
    );
    if (sinSigma === 0) {
      return { distanciaM: 0, azimuteDec: 0 };
    }
    cosSigma = sinU1 * sinU2 + cosU1 * cosU2 * cosLambda;
    sigma = Math.atan2(sinSigma, cosSigma);
    sinAlpha = (cosU1 * cosU2 * sinLambda) / sinSigma;
    cos2Alpha = 1 - sinAlpha * sinAlpha;
    cos2SigmaM = cos2Alpha !== 0 ? cosSigma - (2 * sinU1 * sinU2) / cos2Alpha : 0;

    const C = (f / 16) * cos2Alpha * (4 + f * (4 - 3 * cos2Alpha));
    lambdaP = lambda;
    lambda =
      L +
      (1 - C) *
        f *
        sinAlpha *
        (sigma + C * sinSigma * (cos2SigmaM + C * cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM)));
  }

  // Fallback esférico caso os pontos sejam quase antípodas e não convirjam
  if (iter >= 200) {
    const dLon = ((lon2 - lon1) * Math.PI) / 180;
    const y = Math.sin(dLon) * Math.cos(phi2);
    const x = Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLon);
    let az = (Math.atan2(y, x) * 180) / Math.PI;
    if (az < 0) az += 360;
    return {
      distanciaM: calcularDistanciaHaversineMetros(lat1, lon1, lat2, lon2),
      azimuteDec: az
    };
  }

  const u2 = (cos2Alpha * (a * a - b * b)) / (b * b);
  const A = 1 + (u2 / 16384) * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)));
  const B = (u2 / 1024) * (256 + u2 * (-128 + u2 * (74 - 47 * u2)));
  const deltaSigma =
    B *
    sinSigma *
    (cos2SigmaM +
      (B / 4) *
        (cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM) -
          (B / 6) * cos2SigmaM * (-3 + 4 * sinSigma * sinSigma) * (-3 + 4 * cos2SigmaM * cos2SigmaM)));

  const s = b * A * (sigma - deltaSigma);
  const alpha1 = Math.atan2(
    cosU2 * Math.sin(lambda),
    cosU1 * sinU2 - sinU1 * cosU2 * Math.cos(lambda)
  );
  let azDeg = (alpha1 * 180) / Math.PI;
  if (azDeg < 0) azDeg += 360;

  return { distanciaM: s, azimuteDec: azDeg };
};

// Coordenada do limite internacional Brasil-Paraguai (Faixa de Fronteira)
export const BORDER_LAT = -24.0671222;
export const BORDER_LON = -54.2868778;

/**
 * Calcula a distância geodésica aproximada (Haversine, raio médio 6.371 km) em quilômetros.
 */
export const calcularDistanciaHaversineKm = (
  lat1: number,
  lon1: number,
  lat2: number,
  lon2: number
): number => calcularDistanciaHaversineMetros(lat1, lon1, lat2, lon2) / 1000;

/**
 * UTM → lat/lon a partir de um ponto de referência próximo (plano local + convergência meridiana).
 */
export const utmParaLatLonLocal = (
  ref: { lat: number; lon: number; e: number; n: number },
  fuso: number,
  e: number,
  n: number,
): [number, number] => {
  const rad = Math.PI / 180;
  const phi = ref.lat * rad;
  const metrosPorGrauLat = 111132.92 - 559.82 * Math.cos(2 * phi) + 1.175 * Math.cos(4 * phi);
  const metrosPorGrauLon = 111412.84 * Math.cos(phi) - 93.5 * Math.cos(3 * phi);
  const lon0 = fuso * 6 - 183;
  const gamma = Math.atan(Math.tan((ref.lon - lon0) * rad) * Math.sin(phi));
  const dE = e - ref.e;
  const dN = n - ref.n;
  // O norte da grade está girado de gamma em relação ao norte verdadeiro
  const dEv = dE * Math.cos(gamma) + dN * Math.sin(gamma);
  const dNv = -dE * Math.sin(gamma) + dN * Math.cos(gamma);
  return [ref.lat + dNv / metrosPorGrauLat, ref.lon + dEv / metrosPorGrauLon];
};
