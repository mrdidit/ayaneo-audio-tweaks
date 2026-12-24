package dev.dmgaudio.fix;

import java.util.HashMap;
import java.util.Map;

/**
 * The seasonal themes' header decoration: a pixel tree with a star and presents, one grid per theme.
 * From the Christmas mockups of 2026-12-24. A grid is
 * 33 squares wide and 21 high, top row first; a dot is empty and a letter is a colour of its legend.
 */
final class Festive {
    static final int WIDE = 33, HIGH = 21;

    static final class Art {
        final String[] rows;
        final Map<Character, Integer> colours = new HashMap<>();

        Art(String legend, String... rows) {
            this.rows = rows;
            for (String entry : legend.split(" ")) colours.put(entry.charAt(0), Palette.opaque(Integer.parseInt(entry.substring(2), 16)));
        }

        /** The colour of a square, or 0 for an empty one. */
        int at(int column, int row) {
            Integer colour = colours.get(rows[row].charAt(column));
            return colour == null ? 0 : colour;
        }
    }

    private static final Map<String, Art> ALL = new HashMap<>();
    static {
        ALL.put("candy", new Art("A=F6C445 B=F2444F C=F7F2EC D=4CC76A E=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............CCC................",
                ".............BBABB...............",
                "............CCCCCCC..............",
                "..............BBB................",
                ".............CCCCC...............",
                "............BBBBBDB..............",
                "...........CACCCCCCC.............",
                "..........BBBBBBBBBBB............",
                ".............CCCCC...............",
                "............BBBBBBB..............",
                ".C.C.......CCCACCCCC.............",
                "BBCBB.....BBBBBBBBBBD....B.B.....",
                "BBCBB.B.BCACCCCCCCCCCC..CCBCC.C.C",
                "CCCCC.BBBBBBBBBBBBDBBBB.BBBBB.CCC",
                "BBCBB.CBC.....EEE.......CCBCC.BCB",
                "BBCBB.CBC.....EEE.......CCBCC.BCB"));
        ALL.put("lights", new Art("A=FFC94A B=145C30 C=1F7A40 D=4AA8F5 E=F0524A F=4CC76A G=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............BAC................",
                ".............BCCCC...............",
                "............BDCCCEC..............",
                "..............BFC................",
                ".............BCCCC...............",
                "............BECCCAC..............",
                "...........BCCCCCCCC.............",
                "..........BACCCFCCCDC............",
                ".............BCCCC...............",
                "............BDCCCEC..............",
                ".A.A.......BCCCCCCCC.............",
                "EEAEE.....BECCCACCCFC....E.E.....",
                "EEAEE.A.ABCCCCCCCCCCCC..FFEFF.D.D",
                "AAAAA.AAAECCCACCCFCCCDC.EEEEE.DDD",
                "EEAEE.DAD.....GGG.......FFEFF.ADA",
                "EEAEE.DAD.....GGG.......FFEFF.ADA"));
        ALL.put("snow", new Art("A=F6BE4A B=F4FAFF C=4C7EB8 D=8EC2F2 E=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............CDD................",
                ".............CDBDD...............",
                "............CDDDDDD..............",
                "..............BBB................",
                ".............CDDDD...............",
                "............CDDDDAD..............",
                "...........CBDDDDDDD.............",
                "..........CDDDDDDDDDD............",
                ".............BBBBB...............",
                "............CDDDDDD..............",
                ".D.D.......CDDBDDDDD.............",
                "BBDBB.....CDDDDDDDDDA....B.B.....",
                "BBDBB.B.BCBDDDDDDDDDDD..DDBDD.B.B",
                "DDDDD.BBBDDDDDDDDDADDDD.BBBBB.BBB",
                "BBDBB.ABA.....EEE.......DDBDD.DBD",
                "BBDBB.ABA.....EEE.......DDBDD.DBD"));
        ALL.put("tree", new Art("A=F6C445 B=1F7A40 C=3DBE62 D=4AA8F5 E=F0524A F=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............BCC................",
                ".............BCCCC...............",
                "............ACACAAA..............",
                "..............BDC................",
                ".............BCCCC...............",
                "............BECCCCC..............",
                "...........BCCCCCCCC.............",
                "..........ACACAAACACA............",
                ".............BCCCC...............",
                "............BCCCCDC..............",
                ".A.A.......BCCCCCCCC.............",
                "EEAEE.....BACCCCCCCEC....E.E.....",
                "EEAEE.A.ABECCCCCCCCCDC..AAEAA.A.A",
                "AAAAA.AAAEACACACADACACA.EEEEE.AAA",
                "EEAEE.DAD.....FFF.......AAEAA.EAE",
                "EEAEE.DAD.....FFF.......AAEAA.EAE"));
        ALL.put("santa", new Art("A=FFF6EE B=E8262E C=1F7A40 D=3DBE62 E=F4C24A F=8A5A2E",
                ".................AA..............",
                "................BBA..............",
                "...............BB................",
                "..............BBB................",
                ".............AAAAA...............",
                "..............CDD................",
                ".............CDBDD...............",
                "............CDDDDDD..............",
                "..............CDD................",
                ".............CDDDD...............",
                "............CDDDDED..............",
                "...........CADDDDDDD.............",
                "..........CDDDDDDDDDD............",
                ".............CDDDD...............",
                "............CDDDDDD..............",
                ".A.A.......CDDEDDDDD.............",
                "BBABB.....CDDDDDDDDDB....B.B.....",
                "BBABB.B.BCBDDDDDDDDDDD..EEBEE.A.A",
                "AAAAA.BBBDDDDDDDDDADDDD.BBBBB.AAA",
                "BBABB.ABA.....FFF.......EEBEE.BAB",
                "BBABB.ABA.....FFF.......EEBEE.BAB"));
        ALL.put("ginger", new Art("A=FFF3E0 B=A9682C C=D98E45 D=F0584E E=4CC76A F=7A4A1C",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............BCC................",
                ".............BCDCC...............",
                "............ACACACA..............",
                "..............BCC................",
                ".............BCCCC...............",
                "............BCCCCEC..............",
                "...........BDCCCCCCC.............",
                "..........ACACACACACA............",
                ".............BCCCC...............",
                "............BCCCCCC..............",
                ".A.A.......BCCDCCCCC.............",
                "CCACC.....BCCCCCCCCCE....D.D.....",
                "CCACC.A.ABDCCCCCCCCCCC..AADAA.E.E",
                "AAAAA.AAACACACACACECACA.DDDDD.EEE",
                "CCACC.DAD.....FFF.......AADAA.CEC",
                "CCACC.DAD.....FFF.......AADAA.CEC"));
        ALL.put("nephew", new Art("A=F6C445 B=FFC2DF C=FFB9DA D=FFAFD5 E=F0524A F=FFA6D0 G=FF9CCB H=FF93C6 J=FF89C1 K=B286FF L=FF80BC M=4AA8F5 N=FF77B8 P=FF6DB3 Q=FF64AE R=FFD84A S=FF5AA9 T=FF7EBC U=FF51A4 V=4CC76A W=FF3E9A X=FF479F Y=FFF6EE Z=FF9A3C a=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............CCC................",
                ".............DDEDD...............",
                "............FFFFFFF..............",
                "..............GGG................",
                ".............HHHHH...............",
                "............JJJJJKJ..............",
                "...........LMLLLLLLL.............",
                "..........NNNNNNNNNNN............",
                ".............PPPPP...............",
                "............QQQQQQQ..............",
                ".R.R.......SSSRSSSSS.............",
                "TTRTT.....UUUUUUUUUUV....M.M.....",
                "TTRTT.W.WXEXXXXXXXXXXX..WWMWW.Y.Y",
                "RRRRR.WWWWWWWWWWWWZWWWW.MMMMM.YYY",
                "TTRTT.BWB.....aaa.......WWMWW.TYT",
                "TTRTT.BWB.....aaa.......WWMWW.TYT"));
        ALL.put("wine", new Art("A=E8B04A B=7E2140 C=C93C5E D=FF9A3C E=8A5A2E",
                "...............A.................",
                ".............AAAAA...............",
                "..............AAA................",
                "..............A.A................",
                "...............B.................",
                "..............BCC................",
                ".............BCACC...............",
                "............BCCCCCC..............",
                "..............BCC................",
                ".............BCCCC...............",
                "............BCCCCDC..............",
                "...........BACCCCCCC.............",
                "..........BCCCCCCCCCC............",
                ".............BCCCC...............",
                "............BCCCCCC..............",
                ".C.C.......BCCACCCCC.............",
                "AACAA.....BCCCCCCCCCD....A.A.....",
                "AACAA.A.ABACCCCCCCCCCC..CCACC.C.C",
                "CCCCC.AAACCCCCCCCCDCCCC.AAAAA.CCC",
                "AACAA.CAC.....EEE.......CCACC.ACA",
                "AACAA.CAC.....EEE.......CCACC.ACA"));
    }

    // ------------------------------------------------------------------ the bar's blocks
    //
    // A seasonal theme's "Themed volume bar" (his picks of 2026-12-24): each lit block is a small
    // picture, 13 squares wide and 6 high, top row first. Some themes have a top piece that sits
    // on the top lit blocks and so follows the level (a bow, a head, a star).

    static final int BLOCK_WIDE = 13, BLOCK_HIGH = 6;
    private static final Map<String, Art> BLOCKS = new HashMap<>();
    static {
        BLOCKS.put("candy.bow", new Art("A=F7F2EC B=F2444F",
                "AAAAAAAAAAAAA", "ABBBAAAAABBBA", "ABBBBABABBBBA", "ABBBBBBBBBBBA", "ABBBAABAABBBA", "AAAAABABAAAAA"));
        BLOCKS.put("candy.red", new Art("A=F7F2EC B=F2444F",
                "BBBBBBABBBBBB", "BBBBBBABBBBBB", "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "BBBBBBABBBBBB", "BBBBBBABBBBBB"));
        BLOCKS.put("candy.white", new Art("A=F7F2EC B=F2444F",
                "AAAAAABAAAAAA", "AAAAAABAAAAAA", "BBBBBBBBBBBBB", "BBBBBBBBBBBBB", "AAAAAABAAAAAA", "AAAAAABAAAAAA"));
        BLOCKS.put("lights.15", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF",
                "AAAAAAAAAAAAA", "AAABAAAAAAAAA", "AAAAAAACAAAAA", "AAAAAAAADAAAA", "AAAAAAADEDAAA", "AAAAAAAADAAAA"));
        BLOCKS.put("lights.14", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAACAAAAA", "AAAADAAAAAAAA", "AAAFAAAABAAAA", "AAAAAAABEBAAA", "AAAAAAAABAAAA"));
        BLOCKS.put("lights.13", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "ABAAAAAAAAACA", "AAAAAAAAAACEC", "AAAAAADAAAACA", "AAAAAAAAAAFAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.12", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAADAAAAABA", "ACAAAAAAAAAAA", "AAAAAAAAAAAFA", "AAAAAAAAAAFEF", "AAAAAAAAAAAFA"));
        BLOCKS.put("lights.11", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A F=4AA8F5",
                "AAAAAAAAAADAA", "AAAAABAAADFDA", "AAAAAAAAAADAA", "AAAAAAAAAAAAA", "AACAAAAAAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.10", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "AAAAAACAAFAAA", "AAAAAAABAAAAA", "AAAAAABEBAADA", "AAAAAAABAAAAA"));
        BLOCKS.put("lights.9", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AABFAAAAAAAAA", "AAADAAAAAAAAA", "AAAAACAAAAAAA", "AAAACECAAAAAA", "AAAAACAAAAAAA"));
        BLOCKS.put("lights.8", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAADAABAAA", "AAAAAAAAAACAA", "AAAAFAAAAAAAA", "AAAFEFAAAAAAA", "AAAAFAAAAAAAA"));
        BLOCKS.put("lights.7", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAADAAAAAA", "AAAAADEDAAFAA", "AAAAAACAAAAAA", "AAAABAAAAAAAA", "AAAAAAAAAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.6", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAAACAAAA", "AAAAAAAAAAAAA", "AAAAAAAAABFAA", "AAAAAAAABEDAA", "AAAAAAAAABAAA"));
        BLOCKS.put("lights.5", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAAAAACAA", "AAAAAAAAACECA", "AADAAAAAABCAA", "AAAAAAFAAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.4", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAABAAAAAAA", "AFAAAAAAAAAAA", "FCFAAAAAAAAAA", "AFADAAAAAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.3", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AADAAAAAAAAAA", "ADEDAAAAAABAA", "AADAAAAAAAAAA", "AAAAAAAAAAAAA", "AFAACAAAAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.2", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAAFAAAAA", "AAAAAAAAABAAA", "AACAAAAABEBAA", "ADAAAAAAABAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("lights.1", new Art("A=25304C B=FFC94A C=F0524A D=4CC76A E=FFFFFF F=4AA8F5",
                "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "AAAAAACAAAAAA", "AAAAACECAAAAA", "AADAAAFBAAAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("snow.hat", new Art("A=8EC2F2 B=14213C C=F0524A D=F4FAFF",
                "AAABBBBBBBAAA", "AAABBBBBBBAAA", "AAABBBBBBBAAA", "AAACCCCCCCAAA", "ABBBBBBBBBBBA", "DDDDDDDDDDDDD"));
        BLOCKS.put("snow.head", new Art("B=14213C D=F4FAFF E=FF9A3C",
                "DDDDDDDDDDDDD", "DDDBDDDDDBDDD", "DDDDDDEEEDDDD", "DDDDDDDDDDDDD", "DDBDDDDDDDBDD", "DDDBBBBBBBDDD"));
        BLOCKS.put("snow.ice1", new Art("A=8EC2F2 D=F4FAFF F=5E93CC",
                "DDDDDDDDDDDDD", "DDDADDDADDDAD", "AAAAAADAAAAAA", "AADAAAAAAAAAA", "AAAAAAAADAAAA", "FFFFFFFFFFFFF"));
        BLOCKS.put("snow.ice2", new Art("A=8EC2F2 D=F4FAFF F=5E93CC",
                "DDDDDDDDDDDDD", "DDADDDADDDADD", "AAAAAADAAAAAA", "AAAAADAAAAAAA", "AAAAAAAAAADAA", "FFFFFFFFFFFFF"));
        BLOCKS.put("snow.ice3", new Art("A=8EC2F2 D=F4FAFF F=5E93CC",
                "DDDDDDDDDDDDD", "DADDDADDDADDD", "AAAAAADAAAAAA", "AAAADAAAAAAAA", "AAAAAAAADAAAA", "FFFFFFFFFFFFF"));
        BLOCKS.put("snow.ice4", new Art("A=8EC2F2 D=F4FAFF F=5E93CC",
                "DDDDDDDDDDDDD", "ADDDADDDADDDA", "AAAAAADAAAAAA", "AAADAAAAAAAAA", "AAAAAAAAAADAA", "FFFFFFFFFFFFF"));
        BLOCKS.put("santa.hat", new Art("A=E8262E B=FFF6EE",
                "AAAAAAAAAABBB", "AAAAAAAAAABBB", "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "BBBBBBBBBBBBB", "BBBBBBBBBBBBB"));
        BLOCKS.put("santa.face", new Art("B=FFF6EE C=F2B98C D=2A1A18 E=E0806A",
                "CCCCCCCCCCCCC", "CCCDCCCCCDCCC", "CCCCCCCCCCCCC", "CCCCCEEECCCCC", "BBBBBEEEBBBBB", "BBBBBBBBBBBBB"));
        BLOCKS.put("santa.beard", new Art("A=E8262E B=FFF6EE",
                "BBBBBAAABBBBB", "BBBBBBBBBBBBB", "BBBBBBBBBBBBB", "BBBBBBBBBBBBB", "ABBBBBBBBBBBA", "AAABBBBBBBAAA"));
        BLOCKS.put("santa.belt", new Art("A=E8262E B=FFF6EE F=2E2C36 G=F4C24A",
                "AAAAAABAAAAAA", "FFFFGGGGGFFFF", "FFFFGFFFGFFFF", "FFFFGFFFGFFFF", "FFFFGGGGGFFFF", "AAAAAABAAAAAA"));
        BLOCKS.put("santa.coat", new Art("A=E8262E B=FFF6EE",
                "AAAAAABAAAAAA", "AAAAAABAAAAAA", "AAAAAABAAAAAA", "AAAAAABAAAAAA", "AAAAAABAAAAAA", "AAAAAABAAAAAA"));
        BLOCKS.put("ginger.upper", new Art("A=D98E45 B=FFF6EE",
                "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "AAAAAAAAAAAAA", "AAABBAAABBAAA", "AAABBAAABBAAA", "AAAAAAAAAAAAA"));
        BLOCKS.put("ginger.lower", new Art("A=D98E45 B=FFF6EE C=F0524A D=A9682C",
                "AAAAAAAAAAAAA", "AAAAAACAAAAAA", "AABAAAAAAABAA", "AAABBBBBBBAAA", "AAAAAAAAAAAAA", "DDDDDDDDDDDDD"));
        BLOCKS.put("ginger.odd", new Art("A=D98E45 B=FFF6EE C=F0524A D=A9682C",
                "AABAAAAAAABAA", "ABAAAAAAAAABA", "AABAACCCAABAA", "ABAAACCCAAABA", "AABAAAAAAABAA", "DBDDDDDDDDDBD"));
        BLOCKS.put("ginger.even", new Art("A=D98E45 B=FFF6EE D=A9682C E=4CC76A",
                "ABAAAAAAAAABA", "AABAAAAAAABAA", "ABAAAEEEAAABA", "AABAAEEEAABAA", "ABAAAAAAAAABA", "DDBDDDDDDDBDD"));
        BLOCKS.put("nephew.stopper", new Art("A=BFE8FF B=FFF6EE C=7CC4F0 D=F6C445",
                "......A......", ".....ABA.....", "....ABAAA....", "....AAACA....", ".....ACA.....", "....DDDDD...."));
        BLOCKS.put("nephew.shoulders", new Art("D=F6C445 E=B07A12 F=FFC2DF G=FF7EBC H=FF3E9A",
                "....DDDDD....", "....EEEEE....", ".....FGG.....", "...FGGGGGH...", ".FGGGGGGGGGH.", "FFGGGGGGGGGHH"));
        BLOCKS.put("nephew.1", new Art("A=FFC2DF B=FF3E9A E=FFF6EE K=F0524A L=FF9A3C",
                "AABBBBBBBBBBB", "AABKBEBBBBBBB", "AABBBBBBBBBBB", "AABBBBBBBBBBB", "AABBBBBBLBBBB", "AABBBBBBBBBBB"));
        BLOCKS.put("nephew.2", new Art("A=FFC2DF B=FF3E9A E=FFF6EE H=FFD84A X=FF479F",
                "AAXXXXXHXXXBB", "AAXXXXXXXXXBB", "AAXXXXXXXXXBB", "AAXXXXXXXXXBB", "AAXXXXXXXXXBB", "AAXXXXXXXEXBB"));
        BLOCKS.put("nephew.3", new Art("A=FFC2DF B=FF3E9A C=4AA8F5 D=B286FF E=FFF6EE W=FF51A4",
                "AAWEWWWWWWWBB", "AAWWWWWWWWWBB", "AAWWWWWWWWWBB", "AAWWWWWCWWWBB", "AAWWWWWWDWWBB", "AAWWWWWWWWWBB"));
        BLOCKS.put("nephew.4", new Art("A=FFC2DF B=FF3E9A E=FFF6EE K=F0524A L=FF9A3C V=FF5AA9",
                "AAVVVVEVVVVBB", "AAVVVVVKVVVBB", "AAVVVVVVLVVBB", "AAVVVVVVVVVBB", "AAVVVVVVVVVBB", "AAVVVVVVVVVBB"));
        BLOCKS.put("nephew.5", new Art("A=FFC2DF B=FF3E9A E=FFF6EE G=4CC76A H=FFD84A U=FF64AE",
                "AAUUUUUUUUUBB", "AAUUUUUUUUUBB", "AAUUUUUUEUUBB", "AAUUUUUUUUUBB", "AAHUUUUUUUGBB", "AAUUUUUUUUUBB"));
        BLOCKS.put("nephew.6", new Art("A=FFC2DF B=FF3E9A D=B286FF E=FFF6EE T=FF6DB3",
                "AATTTTTTTTTBB", "AAETTTTTTTTBB", "AATTTTTTTTTBB", "AATTTTTTTTTBB", "AATTTTTTTTTBB", "AATTTTTTTTDBB"));
        BLOCKS.put("nephew.7", new Art("A=FFC2DF B=FF3E9A E=FFF6EE S=FF77B8",
                "AASSSSSSSSSBB", "AASSSSSSSSSBB", "AASSESSSSSSBB", "AASSSSSSSSSBB", "AASSSSSSSSSBB", "AASSSSSSSSSBB"));
        BLOCKS.put("nephew.8", new Art("A=FFC2DF B=FF3E9A G=4CC76A H=FFD84A R=FF80BC",
                "AARRRRGRRHRBB", "AARRRRRRRRRBB", "AARRRRRRRRRBB", "AARRRRRRRRRBB", "AARRRRRRRRRBB", "AARRRRRRRRRBB"));
        BLOCKS.put("nephew.9", new Art("A=FFC2DF B=FF3E9A C=4AA8F5 E=FFF6EE Q=FF89C1",
                "AAQQQQCQQQQBB", "AAQQQQQQQQQBB", "AAQQQQQQQQQBB", "AAQQQQQQQQQBB", "AAQQQQQEQQQBB", "AAQQQQQQQQQBB"));
        BLOCKS.put("nephew.10", new Art("A=FFC2DF B=FF3E9A E=FFF6EE K=F0524A P=FF93C6",
                "AAPPPPPPPPPBB", "AAPPPPPPPPPBB", "AAPPPPPPPPPBB", "AAPPPPPPPPPBB", "AAPPPPPEPPPBB", "AAPPPKPPPPPBB"));
        BLOCKS.put("nephew.11", new Art("A=FFC2DF B=FF3E9A E=FFF6EE G=4CC76A H=FFD84A N=FF9CCB",
                "AANNHNGNNNNBB", "AANNNNNNNNNBB", "AANNENNNNNNBB", "AANNNNNNNNNBB", "AANNNNNNNNNBB", "AANNNNNNNNNBB"));
        BLOCKS.put("nephew.12", new Art("A=FFC2DF B=FF3E9A C=4AA8F5 D=B286FF E=FFF6EE M=FFA6D0",
                "AAMMMMMMMMMBB", "AAMMMMMMEMMBB", "AAMMMMMMCMMBB", "AAMMMMMMMDMBB", "AAMMMMMMMMMBB", "AAMMMMMMMMMBB"));
        BLOCKS.put("nephew.13", new Art("A=FFC2DF B=FF3E9A E=FFF6EE J=FFAFD5 K=F0524A L=FF9A3C",
                "AAJJJJJJJJJBB", "AAJJJJKJJJJBB", "AAJJJJJJJJJBB", "AAJLJJJJJJJBB", "AAJJJJJJJJJBB", "AAJJJJJJJJEBB"));
        BLOCKS.put("nephew.14", new Art("A=FFC2DF B=FF3E9A E=FFF6EE F=FFB9DA G=4CC76A H=FFD84A",
                "AAEFFFFFFFGBB", "AAFFHFFFFFFBB", "AAFFFFFFFFFBB", "AAFFFFFFFFFBB", "AAFFFFFFFFFBB", "AAFFFFFFFFFBB"));
        BLOCKS.put("nephew.15", new Art("A=FFC2DF B=FF3E9A C=4AA8F5 D=B286FF",
                "AAAAAAAAAAABB", "AAAAACAAADABB", "AAAAAAAAAAABB", "AAAAAAAAAAABB", "AAAAAAAAAAABB", "AAAAAAAAAAABB"));
        BLOCKS.put("wine.orange", new Art("A=E46A86 B=C93C5E C=FFE2B0 D=7E2140 E=FF9A3C",
                "AAAAAAAAAAAAA", "BABBCCCCCBBDD", "BABCEECEECBDD", "BABBCCCCCBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD"));
        BLOCKS.put("wine.wine", new Art("A=E46A86 B=C93C5E D=7E2140",
                "BABBBBBBBBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD"));
        BLOCKS.put("wine.bubbles", new Art("A=E46A86 B=C93C5E D=7E2140",
                "BABBBBBBBBBDD", "BABBBBBBABBDD", "BABBBBBBBBBDD", "BABBBABBBBBDD", "BABBBBBBBBBDD", "BABBBBBBBBBDD"));
    }

    /** A block picture by its name ("santa.hat"), or null. */
    static Art named(String name) { return BLOCKS.get(name); }

    private static final String TREE_LEGEND = "A=F6C445 B=3DBE62 C=4AA8F5 D=1F7A40 E=F0524A F=8A5A2E";
    private static final String[] STAR = {"......A......", ".....AAA.....", "...AAAAAAA...", ".....AAA.....", "....AA.AA....", "............."};
    private static final Map<Integer, Art[]> TREES = new HashMap<>();

    /**
     * The Christmas tree for a bar with {@code lit} blocks lit: a trunk at the foot, a star on the
     * top lit block and tiers between them that narrow from 13 squares to 3, each with two baubles.
     */
    static Art[] tree(int lit) {
        Art[] known = TREES.get(lit);
        if (known != null) return known;
        Art[] out = new Art[Math.max(0, lit)];
        for (int index = 0; index < lit; index++) {
            char[][] rows = new char[BLOCK_HIGH][BLOCK_WIDE];
            for (char[] row : rows) java.util.Arrays.fill(row, '.');
            if (index == 0) {
                for (char[] row : rows) row[5] = row[6] = row[7] = 'F';
            } else if (index == lit - 1) {
                for (int row = 0; row < BLOCK_HIGH; row++) rows[row] = STAR[row].toCharArray();
            } else {
                int wide = lit <= 3 ? 13 : (int) Math.floor(13 - 10.0 * (index - 1) / (lit - 3) + 0.5);
                if (wide % 2 == 0) wide++;
                wide = Math.max(3, Math.min(13, wide));
                int left = (BLOCK_WIDE - wide) / 2;
                for (int row = 0; row < BLOCK_HIGH; row++) {
                    for (int column = left; column < left + wide; column++) rows[row][column] = row == BLOCK_HIGH - 1 ? 'D' : 'B';
                }
                // Baubles in turn red, blue, gold; a row here is counted from the block's foot.
                char[] baubles = {'E', 'C', 'A'};
                if (wide > 3) {
                    rows[BLOCK_HIGH - 1 - 3][left + 1 + (index * 3) % (wide - 2)] = baubles[index % 3];
                    rows[BLOCK_HIGH - 1 - 2][left + wide - 2 - (index * 2) % (wide - 2)] = baubles[(index + 1) % 3];
                } else {
                    rows[BLOCK_HIGH - 1 - 3][6] = baubles[index % 3];
                }
            }
            String[] text = new String[BLOCK_HIGH];
            for (int row = 0; row < BLOCK_HIGH; row++) text[row] = new String(rows[row]);
            out[index] = new Art(TREE_LEGEND, text);
        }
        TREES.put(lit, out);
        return out;
    }

    /**
     * The picture of one lit block: {@code index} counts from 0 at the bar's foot, {@code lit}
     * blocks are lit and the bar has {@code max}. Null for a theme that is not seasonal.
     */
    static Art block(Palette theme, int index, int lit, int max) {
        if (theme == null || index < 0 || index >= lit) return null;
        boolean top = index == lit - 1;
        String name;
        switch (theme.id) {
            case "candy": name = top ? "bow" : index % 2 == 0 ? "red" : "white"; break;
            case "lights": name = String.valueOf(index % 15 + 1); break;
            // The fade belongs to the place on the bar, not to the level; a bar of another length takes the nearest of the fifteen.
            case "nephew": name = top ? "stopper" : index == lit - 2 ? "shoulders" : String.valueOf(1 + (max == 15 || max <= 1
                    ? Math.min(index, 14) : Math.min(14, (int) Math.floor(index * 14.0 / (max - 1) + 0.5)))); break;
            case "snow": name = lit == 1 ? "head" : top ? "hat" : index == lit - 2 ? "head" : "ice" + (index % 4 + 1); break;
            case "tree": return tree(lit)[index];
            case "santa": name = top ? "hat" : index == lit - 2 ? "face" : index == lit - 3 ? "beard" : index == 4 ? "belt" : "coat"; break;
            case "ginger": name = top ? "upper" : index == lit - 2 ? "lower" : index % 2 == 0 ? "odd" : "even"; break;
            case "wine": name = top ? "orange" : index % 3 == 1 ? "bubbles" : "wine"; break;
            default: return null;
        }
        return BLOCKS.get(theme.id + "." + name);
    }

    private static final Map<String, String> SPRINKLES = new HashMap<>();
    static {
        SPRINKLES.put("candy", "F2444F F7F2EC");
        SPRINKLES.put("lights", "F0524A FFC94A 4CC76A 4AA8F5");
        SPRINKLES.put("snow", "F4FAFF 8EC2F2");
        SPRINKLES.put("tree", "FFF6EE F6C445");
        SPRINKLES.put("santa", "FFF6EE F4C24A");
        SPRINKLES.put("ginger", "FFF3E0 F0584E 4CC76A");
        // Mostly pale pink, every third one white or a rainbow colour.
        SPRINKLES.put("nephew", "FFC2DF FFF6EE FFC2DF 4AA8F5 FFC2DF FFD84A");
        SPRINKLES.put("wine", "E8B04A FF9A3C");
    }

    /** The colours of a seasonal theme's snowfall over the header card, used in turn; none for any other theme. */
    static int[] sprinkles(Palette theme) {
        String listed = theme == null ? null : SPRINKLES.get(theme.id);
        if (listed == null) return new int[0];
        String[] parts = listed.split(" ");
        int[] out = new int[parts.length];
        for (int index = 0; index < parts.length; index++) out[index] = Palette.opaque(Integer.parseInt(parts[index], 16));
        return out;
    }

    private Festive() { }

    /** The decoration of a seasonal theme, or null for any other theme. */
    static Art of(Palette theme) { return theme == null ? null : ALL.get(theme.id); }
}
